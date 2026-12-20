# CityMind Görev Şablonları (`.agents/templates/`)

Her subagent çağrısından (`invoke_subagent`) önce ilgili kademedeki şablon doldurulup `Prompt` olarak gönderilir.

## Katalog ve Hızlı Eşleştirme

| Kademe | Model (`invoke_subagent`) | Subagent | Şablon |
| :--- | :--- | :--- | :--- |
| **Kademe 1** | `"Gemini Hydrogen (XHigh)"` | `citymind-architect` | [tier1-architecture-adr.md](./tier1-architecture-adr.md) |
| **Kademe 1** | `"Gemini Hydrogen (XHigh)"` | `citymind-debugger` | [tier1-bug-investigation.md](./tier1-bug-investigation.md) |
| **Kademe 2 (High / Medium)** | `"Gemini Carbon (High)"` veya `"Gemini Carbon (Medium)"` | `citymind-simulator-dev`, `citymind-backend-dev`, `citymind-ml-dev`, `citymind-frontend-dev` | [tier2-feature-implementation.md](./tier2-feature-implementation.md) |
| **Kademe 3** | `"Gemini Carbon (Low)"` | `citymind-qa-tester`, `citymind-docs-writer` | [tier3-qa-and-docs.md](./tier3-qa-and-docs.md) |

## Kullanım Notları

- `Model` parametresi hiçbir zaman boş bırakılmaz.
- Paralel kod yazan subagent'lar başlatılırken `Workspace: "share"` veya `"branch"` kullanılır; sıralı/salt-okunur görevlerde `"inherit"` kullanılır.
- Modüller arası veri kontratları (`contracts/`) değiştirilecekse önce `citymind-architect` çalıştırılır.
