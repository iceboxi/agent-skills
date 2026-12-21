// Store and App Review screenshots must have no alpha channel, and simctl screenshots carry one.
// Usage: swift opaque-png.swift <png>...  Fails, writing nothing for that file, if any pixel is not fully opaque;
// otherwise rewrites the PNG in place without the alpha channel.
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

var failed = false
for path in CommandLine.arguments.dropFirst() {
    let url = URL(fileURLWithPath: path)
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
        print("\(path): cannot read"); failed = true; continue
    }
    let width = image.width, height = image.height
    var rgba = [UInt8](repeating: 0, count: width * height * 4)
    let probe = CGContext(data: &rgba, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                          space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    probe.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
    let minAlpha = stride(from: 3, to: rgba.count, by: 4).reduce(UInt8(255)) { min($0, rgba[$1]) }
    guard minAlpha == 255 else { print("\(path): alpha down to \(minAlpha), left unchanged"); failed = true; continue }

    let opaque = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                           space: image.colorSpace ?? CGColorSpaceCreateDeviceRGB(),
                           bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    opaque.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
    let destination = CGImageDestinationCreateWithURL(url as CFURL, UTType.png.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(destination, opaque.makeImage()!, nil)
    guard CGImageDestinationFinalize(destination) else { print("\(path): cannot write"); failed = true; continue }
    print("\(path): opaque, alpha channel removed")
}
exit(failed ? 1 : 0)
