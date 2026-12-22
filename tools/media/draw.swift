// Draws the frames that real_test.py describes. No browser and no screen needed.
import AppKit
let a = CommandLine.arguments, j = try! JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: a[1]))) as! [String: Any]
let w = j["w"] as! Int, h = j["h"] as! Int, cap = j["cap"] as! Double, mono = j["mono"] as! Double, pad = j["pad"] as! Double, top = j["top"] as! Double
func c(_ v: Int) -> NSColor { NSColor(srgbRed: CGFloat(v >> 16 & 255) / 255, green: CGFloat(v >> 8 & 255) / 255, blue: CGFloat(v & 255) / 255, alpha: 1) }
let ink = ["": 0xe9efec, "d": 0x94a39d, "g": 0x7fdca4, "r": 0xff9a8d, "y": 0xf0c36b]
for (n, f) in (j["frames"] as! [[String: Any]]).enumerated() {
    let r = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: w, pixelsHigh: h, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: r); c(0x101614).setFill(); NSRect(x: 0, y: 0, width: w, height: h).fill()
    let wide = Double(w) - 2 * pad, H = Double(h)
    NSAttributedString(string: f["cap"] as! String, attributes: [.font: NSFont.systemFont(ofSize: cap, weight: .semibold), .foregroundColor: c(0xe9efec)]).draw(with: NSRect(x: pad, y: H - pad * 0.8 - top, width: wide, height: top), options: .usesLineFragmentOrigin)
    c(0x2d3935).setFill(); NSRect(x: pad, y: H - pad * 0.8 - top - 14, width: wide, height: 2).fill()
    let s = NSMutableAttributedString(), p = NSMutableParagraphStyle(); p.lineSpacing = mono * 0.3; p.lineBreakMode = .byWordWrapping
    for l in f["lines"] as! [[String]] { s.append(NSAttributedString(string: l[0] + "\n", attributes: [.font: NSFont.monospacedSystemFont(ofSize: mono, weight: "gry".contains(l[1]) && l[1] != "" ? .semibold : .regular), .foregroundColor: c(ink[l[1]]!), .paragraphStyle: p])) }
    s.draw(with: NSRect(x: pad, y: 0, width: wide, height: H - pad * 0.8 - top - 38), options: .usesLineFragmentOrigin)
    try! r.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: a[2] + String(format: "/f%03d.png", n)))
}
