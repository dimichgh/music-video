// Every person in each frame of a folder, small and far ones included: Apple Vision on the frame and on 2x tiles.
// people <dir> -> one JSON line per png/jpg: {"frame": name, "people": [[x, y, w, h, confidence], ...]} (pixels, top-left origin)
import AppKit
import Vision
let dir = URL(fileURLWithPath: CommandLine.arguments[1])
let files = try FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil)
  .filter { ["png", "jpg"].contains($0.pathExtension) }.sorted { $0.lastPathComponent < $1.lastPathComponent }
for f in files {
  guard let im = NSImage(contentsOf: f)?.cgImage(forProposedRect: nil, context: nil, hints: nil) else { continue }
  let W = Double(im.width), H = Double(im.height)
  var boxes: [[Double]] = []
  var tiles = [CGRect(x: 0, y: 0, width: W, height: H)]
  for i in 0..<4 { for j in 0..<3 { tiles.append(CGRect(x: W * Double(i) / 5, y: H * Double(j) / 4, width: W * 0.4, height: H * 0.5)) } }
  for t in tiles {
    guard let c = im.cropping(to: t) else { continue }
    let r = VNDetectHumanRectanglesRequest()
    r.upperBodyOnly = false
    try? VNImageRequestHandler(cgImage: c).perform([r])
    for o in r.results ?? [] where o.confidence > 0.5 {
      let b = o.boundingBox
      let x = t.minX + b.minX * t.width, y = t.minY + (1 - b.maxY) * t.height, w = b.width * t.width, h = b.height * t.height
      // a person cut by a tile's inner edge is half a person: another tile, or the whole frame, has all of them
      if (t.minX > 0 && x - t.minX < 4) || (t.maxX < W - 1 && t.maxX - x - w < 4) || (t.minY > 0 && y - t.minY < 4) || (t.maxY < H - 1 && t.maxY - y - h < 4) { continue }
      // the same person seen in two tiles: keep the larger box
      if let k = boxes.firstIndex(where: { q in
        let ix = max(0, min(q[0] + q[2], x + w) - max(q[0], x)), iy = max(0, min(q[1] + q[3], y + h) - max(q[1], y))
        return ix * iy > 0.45 * min(q[2] * q[3], w * h) }) {
        if w * h > boxes[k][2] * boxes[k][3] { boxes[k] = [x, y, w, h, Double(o.confidence)] }
      } else { boxes.append([x, y, w, h, Double(o.confidence)]) }
    }
  }
  let d = try JSONSerialization.data(withJSONObject: ["frame": f.lastPathComponent, "people": boxes.map { $0.map { ($0 * 100).rounded() / 100 } }])
  print(String(data: d, encoding: .utf8)!)
}
