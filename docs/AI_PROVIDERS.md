# AI provider configuration

Legal Lite must remain usable without a hosted AI API key. The deterministic rules engine is always the fallback.

## Modes

- **Local development:** the Ollama path is enabled by default. Install Ollama and pull the configured model (default `qwen2.5:7b-instruct`). Set `OLLAMA_ENABLED=true` explicitly if your local environment overrides the default. The default Ollama URL is `http://127.0.0.1:11434`.
- **Hosted demo:** leave `CLOUD_INFERENCE_ENABLED=false` and `OLLAMA_ENABLED=false`. Reviews use extraction, rules, prepared examples, and deterministic fallback explanations. Vercel cannot reach Ollama on a developer's laptop at `127.0.0.1`.
- **Optional hosted inference:** disabled by default. Only enable it after reviewing the selected provider's current pricing, free quota, rate limits, and data-use terms. A provider outage, invalid response, or quota limit falls back to rules; the request is not silently sent to another provider or to local AI.

## Supported hosted providers

Only **Google Gemini** and **Groq** are supported. Direct calls to the OpenAI API are intentionally not supported.

Set these backend environment variables together:

| Variable | Purpose |
| --- | --- |
| `CLOUD_INFERENCE_ENABLED` | `true` only when a key is configured and cloud inference is intentionally enabled |
| `CLOUD_PROVIDER` | `gemini` or `groq` |
| `CLOUD_PROVIDER_API_KEY` | Provider API key; store as a Vercel Secret |
| `CLOUD_MODEL` | Optional model override; blank uses the adapter default |

Defaults:

- Gemini: `gemini-2.5-flash`
- Groq: `openai/gpt-oss-20b`

The `openai/gpt-oss-20b` identifier is a model served by Groq; it does not send requests to the OpenAI API. Provider pricing and free quotas can change. Do not assume that a cloud route is permanently free. To avoid cloud charges, keep `CLOUD_INFERENCE_ENABLED=false` and use local Ollama or deterministic fallback.

## Privacy and legal safeguards

- Cloud inference is opt-in and requires the user's explicit cloud consent in the analysis request.
- Before cloud inference, the current pipeline sends only a restricted, locally redacted allowlist of rental-related terms. It does not send the original clause text through the cloud path.
- The allowlist is a conservative filter, **not** a guarantee of anonymisation or a substitute for a privacy review. Do not upload documents containing sensitive information to a hosted provider unless the user has reviewed and accepted the provider's terms.
- Cloud-generated explanations are marked uncertain. The model must not issue legal verdicts or determine legality, validity, or enforceability.
- Provider failures and invalid outputs use deterministic rules/demo fallback. They do not trigger cross-provider failover.
- Legal Lite is a document-understanding aid, not a lawyer and not legal advice.

## Vercel setup

For both **Production** and **Preview**, keep:

```env
CLOUD_INFERENCE_ENABLED=false
OLLAMA_ENABLED=false
```

For a deliberately enabled Gemini or Groq route, add the three cloud variables above to the backend service environment, using a Secret for `CLOUD_PROVIDER_API_KEY`, then redeploy. Never commit API keys or put them in frontend `NEXT_PUBLIC_*` variables.
