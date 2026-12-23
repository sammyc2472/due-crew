// The Mac's own language model, for what a word-by-word judge can't tell. Built on the Mac that runs it, then kept running:
// one JSON request a line on stdin {"instructions", "prompt", "most"}, one JSON answer a line on stdout {"text"} or {"error"}.
// On this computer only: SystemLanguageModel, never Private Cloud Compute.
import Foundation
#if canImport(FoundationModels)
import FoundationModels
#endif

func reply(_ out: [String: String]) {
    if let data = try? JSONSerialization.data(withJSONObject: out), let line = String(data: data, encoding: .utf8) {
        FileHandle.standardOutput.write((line + "\n").data(using: .utf8)!)
    }
}

#if canImport(FoundationModels)
@available(macOS 26.0, *)
func answer(_ req: [String: Any]) async -> [String: String] {
    let model = __MODEL__
    guard case .available = model.availability else { return ["error": "unavailable: \(model.availability)"] }
    do {
        let session = LanguageModelSession(model: model, instructions: req["instructions"] as? String ?? "")
        let options = GenerationOptions(sampling: .greedy, temperature: nil, maximumResponseTokens: req["most"] as? Int ?? 40)
        let r = try await session.respond(to: req["prompt"] as? String ?? "", options: options)
        return ["text": r.content]
    } catch {
        return ["error": String(describing: error)]
    }
}
#endif

while let line = readLine() {
    guard let data = line.data(using: .utf8), let req = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
        reply(["error": "bad request"])
        continue
    }
    var out = ["error": "needs macOS 26 or later"]
    #if canImport(FoundationModels)
    if #available(macOS 26.0, *) { out = await answer(req) }
    #endif
    reply(out)
}
