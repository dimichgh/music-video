// vtx sr IN.mov OUT.mov        : Apple's on-device super resolution x4 (same frames)
// vtx slow IN.mov OUT.mov      : frame interpolation x4 (frame k of the output = source position k/4)
import AVFoundation
import VideoToolbox
@available(macOS 26.0, *) func run() async throws {
  let a = CommandLine.arguments; let mode = a[1]; let asset = AVURLAsset(url: URL(fileURLWithPath: a[2])); let tr = try await asset.loadTracks(withMediaType: .video)[0]
  let sz = try await tr.load(.naturalSize); let W = Int(sz.width), H = Int(sz.height); let out = URL(fileURLWithPath: a[3]); try? FileManager.default.removeItem(at: out)
  var src: [String: Any], dst: [String: Any]; let P = VTFrameProcessor(); var OW = W, OH = H
  if mode == "sr" {
    guard let c = VTSuperResolutionScalerConfiguration(frameWidth: W, frameHeight: H, scaleFactor: 4, inputType: .video, usePrecomputedFlow: false, qualityPrioritization: .normal, revision: VTSuperResolutionScalerConfiguration.defaultRevision) else { fatalError("size not supported") }
    if c.configurationModelStatus != .ready { print("downloading Apple's model"); try await c.downloadConfigurationModel(); print("model ready") }
    try P.startSession(configuration: c); src = c.sourcePixelBufferAttributes; dst = c.destinationPixelBufferAttributes; OW = W * 4; OH = H * 4
  } else {
    guard let c = VTFrameRateConversionConfiguration(frameWidth: W, frameHeight: H, usePrecomputedFlow: false, qualityPrioritization: .quality, revision: VTFrameRateConversionConfiguration.defaultRevision) else { fatalError("size not supported") }
    try P.startSession(configuration: c); src = c.sourcePixelBufferAttributes; dst = c.destinationPixelBufferAttributes
  }
  let rd = try AVAssetReader(asset: asset); let ro = AVAssetReaderTrackOutput(track: tr, outputSettings: src); ro.alwaysCopiesSampleData = true; rd.add(ro); rd.startReading()
  let wr = try AVAssetWriter(outputURL: out, fileType: .mov); let wi = AVAssetWriterInput(mediaType: .video, outputSettings: [AVVideoCodecKey: AVVideoCodecType.proRes422, AVVideoWidthKey: OW, AVVideoHeightKey: OH]); wi.expectsMediaDataInRealTime = false
  let ad = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: wi, sourcePixelBufferAttributes: dst); wr.add(wi); wr.startWriting(); wr.startSession(atSourceTime: .zero)
  func buf() -> CVPixelBuffer { var b: CVPixelBuffer?; var at = dst; at[kCVPixelBufferWidthKey as String] = OW; at[kCVPixelBufferHeightKey as String] = OH; at[kCVPixelBufferIOSurfacePropertiesKey as String] = [String: Any]()
    var f = dst[kCVPixelBufferPixelFormatTypeKey as String]; if let l = f as? [Any] { f = l[0] }; let pf = (f as! NSNumber).uint32Value; at[kCVPixelBufferPixelFormatTypeKey as String] = pf; CVPixelBufferCreate(nil, OW, OH, pf, at as CFDictionary, &b); return b! }
  var k = 0; func put(_ b: CVPixelBuffer) async throws { while !wi.isReadyForMoreMediaData { try await Task.sleep(nanoseconds: 2_000_000) }; if !ad.append(b, withPresentationTime: CMTime(value: CMTimeValue(k), timescale: 24)) { fatalError("write \(String(describing: wr.error))") }; k += 1 }
  var pb: CVPixelBuffer?, pf: VTFrameProcessorFrame?, po: VTFrameProcessorFrame?, n = 0
  while let s = ro.copyNextSampleBuffer() { guard let px = CMSampleBufferGetImageBuffer(s) else { continue }
    let t = CMTime(value: CMTimeValue(n * 4), timescale: 96); let f = VTFrameProcessorFrame(buffer: px, presentationTimeStamp: t)!
    if mode == "sr" { let d = buf(); let o = VTFrameProcessorFrame(buffer: d, presentationTimeStamp: t)!
      try await P.process(parameters: VTSuperResolutionScalerParameters(sourceFrame: f, previousFrame: pf, previousOutputFrame: po, opticalFlow: nil, submissionMode: .sequential, destinationFrame: o)!); try await put(d); po = o
    } else { if let p = pf { let ds = (1...3).map { _ in buf() }; let fs = ds.enumerated().map { VTFrameProcessorFrame(buffer: $1, presentationTimeStamp: CMTime(value: CMTimeValue(n * 4 - 3 + $0), timescale: 96))! }
        try await P.process(parameters: VTFrameRateConversionParameters(sourceFrame: p, nextFrame: f, opticalFlow: nil, interpolationPhase: [0.25, 0.5, 0.75], submissionMode: .sequential, destinationFrames: fs)!); try await put(pb!); for d in ds { try await put(d) } } }
    pb = px; pf = f; n += 1 }
  if mode != "sr", let p = pb { try await put(p) }
  P.endSession(); wi.markAsFinished(); await wr.finishWriting(); print(mode, n, "->", k, "frames", OW, "x", OH)
}
if #available(macOS 26.0, *) { do { try await run() } catch { print("ERROR", error); exit(1) } }
