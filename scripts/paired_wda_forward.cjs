// 只连接显式选定的配对传输；不在USB和Network之间回退。
const fs = require('node:fs');
const net = require('node:net');
const path = require('node:path');
const {createRequire} = require('node:module');
const driverRequire = createRequire(process.env.LOONA_APPIUM_DRIVER_PACKAGE);
const deviceRoot = path.dirname(driverRequire.resolve('appium-ios-device'));
const {Usbmux, getDefaultSocket} = require(path.join(deviceRoot, 'lib', 'usbmux'));
const sockets = new Set();

const transport = process.env.LOONA_WDA_TRANSPORT;
if (!['USB', 'Network'].includes(transport)) throw new Error('Explicit transport required');
async function usbDevice(mux) {
  const devices = (await mux.listDevices()).filter(d =>
    d.Properties.SerialNumber === process.env.LOONA_DEVICE_ID &&
    d.Properties.ConnectionType === transport);
  if (devices.length !== 1) throw new Error('Unique selected paired target required');
  return devices[0];
}

async function main() {
  const lookup = new Usbmux(await getDefaultSocket());
  try {
    if (process.argv.includes('--probe')) {
      const selected = (await lookup.listDevices()).filter(d =>
        d.Properties.SerialNumber === process.env.LOONA_DEVICE_ID &&
        d.Properties.ConnectionType === transport);
      process.stdout.write(JSON.stringify({transport, selected_count: selected.length}) + '\n');
      return;
    }
    await usbDevice(lookup);
  } finally { lookup.close(); }
  const server = net.createServer(async local => {
    sockets.add(local);
    local.on('close', () => sockets.delete(local));
    local.on('error', () => local.destroy());
    let mux;
    try {
      mux = new Usbmux(await getDefaultSocket());
      const target = await usbDevice(mux);
      const remote = await mux.connect(target.Properties.DeviceID, 8100);
      sockets.add(remote);
      remote.on('close', () => { sockets.delete(remote); local.destroy(); });
      remote.on('error', () => local.destroy());
      local.on('close', () => remote.destroy());
      local.pipe(remote); remote.pipe(local);
    } catch (error) {
      process.stderr.write('FORWARD_CONNECT_ERROR:' + error.constructor.name + ':' + String(error.message).replace(/[^a-zA-Z0-9 _:().-]/g, '').slice(0, 160) + '\n');
      if (mux) mux.close();
      local.destroy();
    }
  });
  server.on('error', () => process.exit(2));
  server.listen(0, '127.0.0.1', () => {
    fs.writeFileSync(process.env.LOONA_PORT_FILE, String(server.address().port));
    process.stdout.write('PAIRED_FORWARD_READY\n');
  });
  process.on('SIGTERM', () => {
    for (const socket of sockets) socket.destroy();
    server.close(() => process.exit(0));
  });
}
main().catch(() => { process.stderr.write('SELECTED_PAIRED_TARGET_UNAVAILABLE\n'); process.exit(2); });
