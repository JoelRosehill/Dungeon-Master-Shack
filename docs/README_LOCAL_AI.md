# Setting Up Local AI Models

This guide explains how to configure the Dungeon Master Shack to use local AI models instead of the demo mode.

## Quick Start

```bash
# Run in live mode with local AI
python3 main.py --mode live --model llama3

# Or with a specific endpoint
python3 main.py --mode live --model codellama --endpoint http://localhost:1234
```

## Supported Local AI Providers

### Ollama (Recommended)

[Ollama](https://ollama.ai) is the easiest way to run local AI models.

```bash
# Install Ollama
brew install ollama  # macOS
# or: curl -fsSL https://ollama.ai/install.sh | sh  # Linux

# Start Ollama
ollama serve

# Pull models
ollama pull llama3      # General purpose
ollama pull codellama  # Code-focused
ollama pull mistral    # Fast alternative
ollama pull phi3       # Lightweight
ollama pull mistral    # Balanced
ollama pull nomic-embed-text  # Embeddings
```

### LM Studio

[LM Studio](https://lmstudio.ai) provides a GUI and supports more models.

1. Download from lmstudio.ai
2. Run the app and load a model
3. Start the local server (usually `http://localhost:1234`)

## Recommended Models for 6 AI Agents

For optimal performance with 6 concurrent agents:

| Model | Purpose | Size |
|-------|---------|------|
| **llama3:8b** | DM / Primary logic | ~5GB |
| **codellama:7b** | Programmers | ~4GB |
| **mistral:7b** | Testers | ~4GB |
| **phi3:14b** | Bug fixing | ~8GB |
| **qwen2:7b** | General tasks | ~4GB |
| **llama3:70b** | Complex review | ~40GB |

*Note: Use smaller models (7b) if VRAM is limited.*

## Configuration

### Environment Variables

```bash
# Set default endpoint
export OLLAMA_BASE_URL=http://localhost:11434
export OLLAMA_MODEL=llama3
```

### Command Line Options

```bash
python3 main.py --help
```

Options:
- `--mode`: `demo` (mock), `live` (AI), `auto` (try live, fallback to demo)
- `--model`: Model name (default: llama3)
- `--endpoint`: URL to local AI (default: http://localhost:11434)

## Troubleshooting

### Connection Refused
- Ensure Ollama is running: `ollama serve`
- Or LM Studio server is started

### Out of Memory
- Use smaller models (7b instead of 70b)
- Run fewer concurrent agents

### Slow Responses
- Use `mistral` or `phi3` for faster inference
- Close other applications using GPU

## Testing Your Setup

```bash
# Test connection
curl http://localhost:11434/api/generate -d '{"model": "llama3", "prompt": "hi", "stream": false}'

# Run with live mode
python3 main.py --mode live --model llama3
```
