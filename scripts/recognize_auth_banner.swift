import Foundation
import ImageIO
import Vision

// 只返回固定错误枚举；截图、OCR原文和邮箱不落盘、不输出。
do {
    let data = FileHandle.standardInput.readDataToEndOfFile()
    guard let source = CGImageSourceCreateWithData(data as CFData, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
        exit(2)
    }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    request.recognitionLanguages = ["zh-Hans", "en-US"]
    // 顶部提示条；正常表单的邮箱和密码区域不作为识别目标。
    request.regionOfInterest = CGRect(x: 0, y: 0.73, width: 1, height: 0.22)
    try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
    let ignored = CharacterSet.whitespacesAndNewlines.union(.punctuationCharacters)
    let text = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
        .joined().components(separatedBy: ignored).joined()
    if CommandLine.arguments.dropFirst().elementsEqual(["--password-rejected"]) {
        let found = text.contains("密码错误请重试")
        print(found ? "{\"password_rejected\":true}" : "{\"password_rejected\":false}")
    } else if CommandLine.arguments.dropFirst().elementsEqual(["--network-feedback"]) {
        let category = text.contains("请确保网络连接正常并重试") ? "network"
            : text.contains("请求超时请重试") ? "timeout"
            : text.contains("请求失败请重试") ? "request_failed" : "none"
        print("{\"network_feedback\":\"\(category)\"}")
    } else {
        let found = text.contains("请求失败请重试")
        print(found ? "{\"request_failed\":true}" : "{\"request_failed\":false}")
    }
} catch {
    exit(3)
}
