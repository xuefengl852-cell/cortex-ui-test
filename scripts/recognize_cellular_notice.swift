import Foundation
import ImageIO
import Vision

// 只识别已走查的普通系统网络提示；不处理人机验证，不输出截图或OCR文字。
do {
    let data = FileHandle.standardInput.readDataToEndOfFile()
    guard let source = CGImageSourceCreateWithData(data as CFData, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { exit(2) }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    request.recognitionLanguages = ["zh-Hans", "en-US"]
    request.regionOfInterest = CGRect(x: 0, y: 0.75, width: 1, height: 0.25)
    try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
    let ignored = CharacterSet.whitespacesAndNewlines.union(.punctuationCharacters)
    let rows = (request.results ?? []).compactMap { observation -> (String, CGRect)? in
        guard let text = observation.topCandidates(1).first?.string else { return nil }
        return (text.components(separatedBy: ignored).joined(), observation.boundingBox)
    }
    let text = rows.map { $0.0 }.joined()
    guard text.contains("蜂窝数据已关闭"),
          text.contains("打开蜂窝数据或使用无线局域网访问"),
          let ok = rows.first(where: { $0.0 == "好" }),
          let settings = rows.first(where: { $0.0 == "设置" }),
          ok.1.midX < 0.48, settings.1.midX > 0.52,
          abs(ok.1.midY - settings.1.midY) < 0.04 else {
        print("{\"cellular_off_notice\":false}")
        exit(0)
    }
    // Vision在设置ROI后返回相对ROI的坐标，先转换回整张截图。
    let result: [String: Any] = ["cellular_off_notice": true,
                                "x": ok.1.midX, "y": 1 - (0.75 + 0.25 * ok.1.midY)]
    let output = try JSONSerialization.data(withJSONObject: result)
    print(String(data: output, encoding: .utf8)!)
} catch { exit(3) }
