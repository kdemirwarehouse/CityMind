# CityMind Agents Plugin

`citymind-agents`, **CityMind** akıllı şehir projesi için özel olarak yapılandırılmış çalışma alanı plugin'idir. 3 kademeli **Hydrogen / Carbon** model yönlendirmesine göre çalışan 8 uzman subagent, çalışma kuralları ve görev dağıtım kılavuzu (skill) içerir.

## 3 Kademeli Model ve Subagent Matrisi

| Kademe | Model (`invoke_subagent`) | Subagent | Sorumluluk Alanı |
| :--- | :--- | :--- | :--- |
| **Kademe 1** | `"Gemini Hydrogen (XHigh)"` | `citymind-architect` | Sistem mimarisi, ADR'ler, modüller arası veri kontratları/şemalar, güvenlik ve ölçeklenebilirlik tasarımı |
| **Kademe 1** | `"Gemini Hydrogen (XHigh)"` | `citymind-debugger` | Zorlu kök neden analizi, eşzamanlılık/async hataları, streaming geri basıncı, ML sayısal/pipeline hataları |
| **Kademe 2** | `"Gemini Carbon (High)"` / `"Gemini Carbon (Medium)"` | `citymind-simulator-dev` | Sanal şehir sensör simülatörü (trafik, hava kalitesi, enerji tüketimi) |
| **Kademe 2** | `"Gemini Carbon (High)"` / `"Gemini Carbon (Medium)"` | `citymind-backend-dev` | Gerçek zamanlı veri akışı, WebSocket/streaming, depolama ve REST API |
| **Kademe 2** | `"Gemini Carbon (High)"` / `"Gemini Carbon (Medium)"` | `citymind-ml-dev` | Anomali tespiti ve tahminleme ML pipeline'ları, özellik mühendisliği, model servis arayüzleri |
| **Kademe 2** | `"Gemini Carbon (High)"` / `"Gemini Carbon (Medium)"` | `citymind-frontend-dev` | Harita tabanlı web dashboard, canlı telemetri görselleştirme ve uyarı katmanları |
| **Kademe 3** | `"Gemini Carbon (Low)"` | `citymind-qa-tester` | Birim/entegrasyon testleri, fixture/mock veriler, lint/format/tip kontrolü doğrulamaları |
| **Kademe 3** | `"Gemini Carbon (Low)"` | `citymind-docs-writer` | README, API/şema dokümantasyonu, işletim kılavuzu (runbook) ve değişiklik kaydı yazımı |

## İçerik

- `plugin.json` — Plugin manifest dosyası
- `rules/AGENTS.md` — Plugin etkinken her zaman uygulanan çalışma kuralları
- `skills/citymind-dispatch/SKILL.md` — Görev sınıflandırma ve subagent yönlendirme kılavuzu
- `agents/*.md` — 8 uzman subagent tanımı

Görev şablonları için kök dizindeki `.agents/templates/` klasörüne bakın.
