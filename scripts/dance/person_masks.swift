// Masks for every frame of the dance reference, made on this Mac with Apple Vision (nothing is uploaded).
//
//   swiftc -O person_masks.swift -o person_masks && ./person_masks <frames dir with f0000.png ...> <out dir>
//
// Per frame fNNNN.png it writes:
//   fNNNN-person.png   VNGeneratePersonSegmentationRequest (accurate): every person, one soft mask
//   fNNNN-fgK.png      VNGenerateForegroundInstanceMaskRequest: each separate subject (it splits the two dancers;
//                      the person-instance request found the woman only faintly)
// and one JSON line per frame in <out>/index.jsonl listing the subject indices. All masks are 8-bit at frame size.
import AppKit
import CoreImage
import Foundation
import Vision

let args = CommandLine.arguments
guard args.count == 3 else { print("usage: person_masks <frames> <out>"); exit(2) }
let inDir = URL(fileURLWithPath: args[1]), outDir = URL(fileURLWithPath: args[2])
try FileManager.default.createDirectory(at: outDir, withIntermediateDirectories: true)
let frames = try FileManager.default.contentsOfDirectory(atPath: inDir.path)
    .filter { $0.hasPrefix("f") && $0.hasSuffix(".png") }.sorted()
let ctx = CIContext()
let gray = CGColorSpaceCreateDeviceGray()
var index = ""

func save(_ img: CIImage, _ name: String) throws {
    try ctx.writePNGRepresentation(of: img, to: outDir.appendingPathComponent(name), format: .L8, colorSpace: gray)
}

for (n, name) in frames.enumerated() {
    let url = inDir.appendingPathComponent(name)
    let stem = (name as NSString).deletingPathExtension
    let size = CIImage(contentsOf: url)!.extent.size
    let handler = VNImageRequestHandler(url: url)
    let person = VNGeneratePersonSegmentationRequest()
    person.qualityLevel = .accurate
    person.outputPixelFormat = kCVPixelFormatType_OneComponent8
    let fg = VNGenerateForegroundInstanceMaskRequest()
    try handler.perform([person, fg])
    if let m = person.results?.first?.pixelBuffer {
        let img = CIImage(cvPixelBuffer: m)
        try save(img.transformed(by: CGAffineTransform(scaleX: size.width / img.extent.width,
                                                       y: size.height / img.extent.height)), "\(stem)-person.png")
    }
    var found: [Int] = []
    if let o = fg.results?.first {
        for i in o.allInstances {
            let b = try o.generateScaledMaskForImage(forInstances: IndexSet(integer: i), from: handler)
            try save(CIImage(cvPixelBuffer: b), "\(stem)-fg\(i).png")
            found.append(i)
        }
    }
    index += "{\"frame\": \"\(name)\", \"fg\": \(found)}\n"
    if n % 100 == 0 { print("\(n)/\(frames.count)"); fflush(stdout) }
}
try index.write(to: outDir.appendingPathComponent("index.jsonl"), atomically: true, encoding: .utf8)
print("done \(frames.count) frames")
