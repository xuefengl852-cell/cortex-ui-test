// 仅连接配置手机的USB记录；不能回退到同设备的Wi-Fi配对记录。
const fs = require('node:fs');
const net = require('node:net');
const path = require('node:path');
const {createRequire} = require('node:module');
const driverRequire = createRequire(process.env.LOONA_APPIUM_DRIVER_PACKAGE);
const deviceRoot = path.dirname(driverRequire.resolve('appium-ios-device'));
const {Usbmux, getDefaultSocket} = require(path.join(deviceRoot, 'lib', 'usbmux'));
const sockets = new Set();

async function usbDevice(mux) {
  const devices = (await mux.listDevices()).filter(d =>
    d.Properties.SerialNumber === process.env.LOONA_DEVICE_ID &&
    d.Properties.ConnectionType === 'USB');
  if (devices.length !== 1) throw new Error('Unique USB target required');
  return devices[0];
}

async function main() {
  const lookup = new Usbmux(await getDefaultSocket());
  try { await usbDevice(lookup); } finally { lookup.close(); }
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
    } catch {
      if (mux) mux.close();
      local.destroy();
    }
  });
  server.on('error', () => process.exit(2));
  server.listen(0, '127.0.0.1', () => {
    fs.writeFileSync(process.env.LOONA_PORT_FILE, String(server.address().port));
    process.stdout.write('USB_ONLY_FORWARD_READY\n');
  });
  process.on('SIGTERM', () => {
    for (const socket of sockets) socket.destroy();
    server.close(() => process.exit(0));
  });
}
main().catch(() => { process.stderr.write('USB_ONLY_TARGET_UNAVAILABLE\n'); process.exit(2); });
