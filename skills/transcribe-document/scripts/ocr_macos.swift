// ocr_macos.swift — OCR PDF pages or an image file with the macOS Vision framework.
//
// Usage: ocr_macos <file.pdf|image> <pages: "1,2,5"> [languages: "en-US,fr-FR"]
//   PDF:   each listed page is rendered at 3x, then recognised.
//   Image: any format ImageIO reads (PNG, JPEG, HEIC/HEIF, TIFF, GIF, BMP, WebP…). The primary
//          image is page 1, flattened onto white (transparent PNGs); its EXIF orientation is
//          applied, so rotated phone photos read upright.
// Output: JSON object {"1": "text…", "2": "text…"} on stdout.
//
// Called by pdf_lib.ocr_pages() and image_lib.ocr_image(); compiled once into the cache by
// pdf_lib.vision_binary().

import Foundation
import PDFKit
import Vision
import AppKit
import ImageIO

func fail(_ msg: String) -> Never {
    FileHandle.standardError.write((msg + "\n").data(using: .utf8)!)
    exit(1)
}

let args = CommandLine.arguments
guard args.count >= 3 else { fail("usage: ocr_macos <file.pdf|image> <pages> [languages]") }
let url = URL(fileURLWithPath: args[1])
let pages = args[2].split(separator: ",").compactMap { Int($0) }
let languages = args.count >= 4 ? args[3].split(separator: ",").map(String.init) : []

func render(_ page: PDFPage, scale: CGFloat = 3.0) -> CGImage? {
    let box = page.bounds(for: .mediaBox)
    let w = Int(box.width * scale), h = Int(box.height * scale)
    guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                              space: CGColorSpaceCreateDeviceRGB(),
                              bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return nil }
    ctx.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
    ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
    ctx.scaleBy(x: scale, y: scale)
    ctx.translateBy(x: -box.origin.x, y: -box.origin.y)
    page.draw(with: .mediaBox, to: ctx)
    return ctx.makeImage()
}

// Draw an image onto an opaque white canvas: Vision reads transparent pixels as black,
// so black text on a transparent PNG background would come out empty.
func flatten(_ img: CGImage) -> CGImage? {
    let w = img.width, h = img.height
    guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                              space: CGColorSpaceCreateDeviceRGB(),
                              bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
    ctx.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
    ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
    ctx.draw(img, in: CGRect(x: 0, y: 0, width: w, height: h))
    return ctx.makeImage()
}

// Returns (image, orientation) for page n, or nil when it cannot be loaded.
typealias PageImage = (CGImage, CGImagePropertyOrientation)
let loadPage: (Int) -> PageImage?
if url.pathExtension.lowercased() == "pdf" {
    guard let doc = PDFDocument(url: url) else { fail("cannot open PDF") }
    loadPage = { n in
        guard n >= 1, n <= doc.pageCount, let page = doc.page(at: n - 1), let img = render(page) else { return nil }
        return (img, .up)
    }
} else {
    guard let src = CGImageSourceCreateWithURL(url as CFURL, nil), CGImageSourceGetCount(src) > 0 else {
        fail("cannot open image")
    }
    let index = CGImageSourceGetPrimaryImageIndex(src)
    loadPage = { n in
        guard n == 1, let raw0 = CGImageSourceCreateImageAtIndex(src, index, nil),
              let img = flatten(raw0) else { return nil }
        let props = CGImageSourceCopyPropertiesAtIndex(src, index, nil) as? [CFString: Any]
        let raw = (props?[kCGImagePropertyOrientation] as? NSNumber)?.uint32Value ?? 1
        return (img, CGImagePropertyOrientation(rawValue: raw) ?? .up)
    }
}

var result: [String: String] = [:]
for n in pages {
    guard let (img, orientation) = loadPage(n) else { result[String(n)] = ""; continue }
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.usesLanguageCorrection = true
    if !languages.isEmpty { req.recognitionLanguages = languages }
    else if #available(macOS 13.0, *) { req.automaticallyDetectsLanguage = true }
    do { try VNImageRequestHandler(cgImage: img, orientation: orientation, options: [:]).perform([req]) }
    catch { result[String(n)] = ""; continue }
    // Sort top-to-bottom, then left-to-right (Vision origin is bottom-left).
    let obs = (req.results ?? []).sorted {
        abs($0.boundingBox.midY - $1.boundingBox.midY) > 0.01
            ? $0.boundingBox.midY > $1.boundingBox.midY
            : $0.boundingBox.minX < $1.boundingBox.minX
    }
    // Join observations on the same visual line with spaces.
    var lines: [String] = []
    var lastY: CGFloat? = nil
    for o in obs {
        guard let s = o.topCandidates(1).first?.string else { continue }
        if let y = lastY, abs(y - o.boundingBox.midY) <= 0.01, !lines.isEmpty {
            lines[lines.count - 1] += "  " + s
        } else { lines.append(s) }
        lastY = o.boundingBox.midY
    }
    result[String(n)] = lines.joined(separator: "\n")
}

let data = try! JSONSerialization.data(withJSONObject: result, options: [.sortedKeys])
FileHandle.standardOutput.write(data)
