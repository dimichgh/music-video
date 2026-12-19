// Faces in every frame, found on this Mac with Apple Vision (nothing is uploaded).
//
//   swiftc -O faces.swift -o faces && ./faces <frames dir with f0000.png ...>  > faces.jsonl
//
// One JSON line per frame: {"frame": "f0000", "w": W, "h": H, "faces": [{"box": [x, y, w, h] (pixels, top-left
// origin), "yaw": deg, "pitch": deg, "roll": deg, "mouth": inner-lip opening / face height, "eye_l": eye height /
// width, "eye_r": ..., "conf": c}]}. Yaw and pitch near 0 mean the face points at the camera.
import AppKit
import Foundation
import Vision

let args = CommandLine.arguments
guard args.count == 2 else { print("usage: faces <frames dir>"); exit(2) }
let inDir = URL(fileURLWithPath: args[1])
let frames = try FileManager.default.contentsOfDirectory(atPath: inDir.path)
    .filter { $0.hasPrefix("f") && ($0.hasSuffix(".png") || $0.hasSuffix(".jpg")) }.sorted()

func extent(_ r: VNFaceLandmarkRegion2D?) -> (CGFloat, CGFloat) {
    guard let r = r, r.pointCount > 0 else { return (0, 0) }
    let p = r.normalizedPoints
    let xs = p.map { $0.x }, ys = p.map { $0.y }
    return ((xs.max()! - xs.min()!), (ys.max()! - ys.min()!))
}

func deg(_ n: NSNumber?) -> Double? { n.map { $0.doubleValue * 180.0 / .pi } }

for name in frames {
    let url = inDir.appendingPathComponent(name)
    guard let img = NSImage(contentsOf: url), let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { continue }
    let W = CGFloat(cg.width), H = CGFloat(cg.height)
    let rect = VNDetectFaceRectanglesRequest()
    rect.revision = VNDetectFaceRectanglesRequestRevision3
    let handler = VNImageRequestHandler(cgImage: cg, options: [:])
    try? handler.perform([rect])
    let req = VNDetectFaceLandmarksRequest()
    req.revision = VNDetectFaceLandmarksRequestRevision3
    req.inputFaceObservations = rect.results ?? []
    try? handler.perform([req])
    var out: [[String: Any]] = []
    for f in req.results ?? [] {
        let b = f.boundingBox
        var d: [String: Any] = ["box": [Int(b.minX * W), Int((1 - b.maxY) * H), Int(b.width * W), Int(b.height * H)],
                                "conf": Double(f.confidence)]
        if let v = deg(f.yaw) { d["yaw"] = (v * 10).rounded() / 10 }
        if let v = deg(f.pitch) { d["pitch"] = (v * 10).rounded() / 10 }
        if let v = deg(f.roll) { d["roll"] = (v * 10).rounded() / 10 }
        if let lm = f.landmarks {
            let (_, mh) = extent(lm.innerLips)
            d["mouth"] = Double((mh * 1000).rounded() / 1000)
            let (lw, lh) = extent(lm.leftEye), (rw, rh) = extent(lm.rightEye)
            if lw > 0 { d["eye_l"] = Double((lh / lw * 1000).rounded() / 1000) }
            if rw > 0 { d["eye_r"] = Double((rh / rw * 1000).rounded() / 1000) }
            // gaze proxy: pupil offset from the eye's centre, in eye widths (0 = looking straight out of the face)
            var offs: [Double] = []
            for (eye, pupil) in [(lm.leftEye, lm.leftPupil), (lm.rightEye, lm.rightPupil)] {
                if let e = eye, let p = pupil, e.pointCount > 0, p.pointCount > 0 {
                    let xs = e.normalizedPoints.map { $0.x }
                    let cx = (xs.max()! + xs.min()!) / 2, w = xs.max()! - xs.min()!
                    if w > 0 { offs.append(Double((p.normalizedPoints[0].x - cx) / w)) }
                }
            }
            if !offs.isEmpty { d["gaze_x"] = (offs.reduce(0, +) / Double(offs.count) * 1000).rounded() / 1000 }
        }
        out.append(d)
    }
    let line: [String: Any] = ["frame": (name as NSString).deletingPathExtension, "w": Int(W), "h": Int(H), "faces": out]
    let data = try JSONSerialization.data(withJSONObject: line, options: [.sortedKeys])
    print(String(data: data, encoding: .utf8)!)
}
