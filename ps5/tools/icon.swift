import AppKit
// Render the shared pixel Orbit mark at the launcher-required size.
let root = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
    .deletingLastPathComponent().deletingLastPathComponent()
guard let logo = NSImage(contentsOf: root.appendingPathComponent("assets/brand/orbit-mark.png")) else {
    fatalError("Missing shared Orbit Play logo")
}
let image = NSImage(size: NSSize(width: 512, height: 512))
image.lockFocus()
NSColor(red: 53.0/255, green: 35.0/255, blue: 52.0/255, alpha: 1).setFill()
NSBezierPath(rect: NSRect(x: 0, y: 0, width: 512, height: 512)).fill()
NSGraphicsContext.current?.imageInterpolation = .high
logo.draw(in: NSRect(x: 32, y: 32, width: 448, height: 448))
image.unlockFocus()
let rep = NSBitmapImageRep(data: image.tiffRepresentation!)!
try rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
