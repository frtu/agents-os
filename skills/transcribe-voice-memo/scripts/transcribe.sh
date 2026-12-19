#!/bin/bash
set -euo pipefail

# Transcribe a voice memo using Whisper and format output with template.
#
# Engines (auto-detected, first available wins, override with WHISPER_ENGINE):
#   whisper-cpp  - /opt/homebrew/bin/whisper-cli + ggml model (default when present)
#   openai       - `whisper` CLI (openai-whisper pip package, MPS via torch)
#
# Pipeline (whisper-cpp path):
#   1. ffmpeg converts m4a -> 16 kHz mono wav (whisper.cpp reads wav only)
#   2. Silero VAD gates decoding to speech segments only (skips music/silence;
#      empty speech = corrupt/ambient recording -> fail fast, no hallucination)
#   3. Quality guard scans the transcript for hallucination loops; a corrupted
#      MPS output is retried on CPU and both are kept for comparison
#
# Usage: transcribe.sh <audio_path> <language> <output_path> [device]
#
# Arguments:
#   audio_path  - Path to the .m4a (or wav/flac/mp3/ogg) file
#   language    - Language for transcription (English, French, auto, ...)
#   output_path - Path for the output markdown file
#   device      - (optional, openai engine only) "auto" (default), "mps", "cpu"
#                 auto: evaluates MPS failure risk and chooses the device
#
# Environment:
#   WHISPER_ENGINE        - force engine: "whisper-cpp" or "openai"
#   WHISPER_MODEL         - ggml model path (default: ~/.cache/whisper/ggml-large-v3-turbo.bin)
#   WHISPER_VAD_MODEL     - silero ggml path (default: ~/.cache/whisper/ggml-silero-v5.1.2.bin)
#   QUALITY_GUARD         - "off" to skip the hallucination check
#   VOICE_MEMO_RISK_CONFIG - (openai engine) thresholds JSON override

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(dirname "$SCRIPT_DIR")"
TEMPLATE_FILE="$SKILL_DIR/references/transcribe_template.md"
MPS_FAILURE_LOG="$SKILL_DIR/.mps_failures"
QUALITY_GUARD_PY="$SCRIPT_DIR/quality_guard.py"

WHISPER_CPP_BIN="${WHISPER_CPP_BIN:-/opt/homebrew/bin/whisper-cli}"
DEFAULT_GGML_MODEL="$HOME/.cache/whisper/ggml-large-v3-turbo.bin"
DEFAULT_VAD_MODEL="$HOME/.cache/whisper/ggml-silero-v5.1.2.bin"

export PYTHONPATH="$SCRIPT_DIR:${PYTHONPATH:-}"
run_voice_memo() { python3 -m voice_memo "$@"; }
run_mode_selection() { python3 -m mode_selection "$@"; }

if [[ $# -lt 3 ]]; then
    echo "Usage: $0 <audio_path> <language> <output_path> [device]" >&2
    exit 1
fi

AUDIO_PATH="$1"
LANGUAGE="$2"
OUTPUT_PATH="$3"
DEVICE="${4:-auto}"

[[ -f "$AUDIO_PATH" ]] || { echo "Error: Audio file not found: $AUDIO_PATH" >&2; exit 1; }
[[ -f "$TEMPLATE_FILE" ]] || { echo "Error: Template file not found: $TEMPLATE_FILE" >&2; exit 1; }

# --------------------------------------------------------------- engine select
detect_engine() {
    if [[ -n "${WHISPER_ENGINE:-}" ]]; then
        echo "$WHISPER_ENGINE"
    elif [[ -x "$WHISPER_CPP_BIN" && -f "${WHISPER_MODEL:-$DEFAULT_GGML_MODEL}" ]]; then
        echo "whisper-cpp"
    elif command -v whisper >/dev/null 2>&1; then
        echo "openai"
    else
        echo "none"
    fi
}

ENGINE=$(detect_engine)
if [[ "$ENGINE" == "none" ]]; then
    echo "Error: no Whisper engine found." >&2
    echo "  Install whisper.cpp:  brew install whisper-cpp && bash models/download-vad-model.sh silero-v5.1.2 ~/.cache/whisper" >&2
    echo "  or openai-whisper:    pip install openai-whisper" >&2
    exit 1
fi
GGML_MODEL="${WHISPER_MODEL:-$DEFAULT_GGML_MODEL}"
VAD_MODEL="${WHISPER_VAD_MODEL:-$DEFAULT_VAD_MODEL}"

# ------------------------------------------------------------------- metadata
META_OUTPUT=$(run_voice_memo metadata "$AUDIO_PATH")
DURATION=$(echo "$META_OUTPUT" | grep "^duration:" | cut -d: -f2)
BITRATE=$(echo "$META_OUTPUT" | grep "^bitrate:" | cut -d: -f2)
RECORDING_NAME=$(echo "$META_OUTPUT" | grep "^title:" | cut -d: -f2-)
FILE_SIZE=$(echo "$META_OUTPUT" | grep "^file_size:" | cut -d: -f2)
SAMPLE_RATE=$(echo "$META_OUTPUT" | grep "^sample_rate:" | cut -d: -f2)
CHANNELS=$(echo "$META_OUTPUT" | grep "^channels:" | cut -d: -f2)
CODEC=$(echo "$META_OUTPUT" | grep "^codec:" | cut -d: -f2)
[[ -z "$RECORDING_NAME" ]] && RECORDING_NAME=$(basename "${AUDIO_PATH%.*}")

# ------------------------------------------------- MPS risk (openai engine only)
RISK_LEVEL=""
RISK_SCORE=0
if [[ "$ENGINE" == "openai" && "$DEVICE" == "auto" ]]; then
    echo "MPS Risk Evaluation:"
    RISK_ARGS="--failure-log $MPS_FAILURE_LOG"
    [[ -n "${VOICE_MEMO_RISK_CONFIG:-}" ]] && RISK_ARGS="$RISK_ARGS --config $VOICE_MEMO_RISK_CONFIG"
    [[ "$DURATION" != "unknown" ]] && RISK_ARGS="$RISK_ARGS --duration $DURATION"
    [[ "$BITRATE" != "unknown" ]] && RISK_ARGS="$RISK_ARGS --bitrate $BITRATE"
    RISK_OUTPUT=$(run_mode_selection evaluate $RISK_ARGS)
    RISK_LEVEL=$(echo "$RISK_OUTPUT" | grep "^level:" | cut -d: -f2)
    RISK_SCORE=$(echo "$RISK_OUTPUT" | grep "^score:" | cut -d: -f2)
    USE_CPU=$(echo "$RISK_OUTPUT" | grep "^use_cpu:" | cut -d: -f2)
    RISK_REASONS=$(echo "$RISK_OUTPUT" | grep "^reasons:" | cut -d: -f2)
    echo "  Duration: ${DURATION}s"
    echo "  Bitrate: ${BITRATE}kbps"
    echo "  Risk: $RISK_LEVEL (score: $RISK_SCORE)"
    [[ "$RISK_REASONS" != "none" ]] && echo "  Factors: $RISK_REASONS"
    echo ""
    if [[ "$USE_CPU" == "1" ]]; then
        DEVICE="cpu"; echo "Using CPU (MPS risk too high)"
    else
        DEVICE="mps"; echo "Using MPS (acceptable risk)"
    fi
    echo ""
fi

ACTUAL_DEVICE="$DEVICE"

TEMP_DIR=$(mktemp -d)
trap 'rm -rf "$TEMP_DIR"' EXIT
TODAY=$(date +%Y-%m-%d)
START_TIME=$(date +%s)
ERROR_LOG="$TEMP_DIR/whisper_error.log"

echo "Engine: $ENGINE"
echo "Transcribing: $RECORDING_NAME"
echo "Language: $LANGUAGE"
echo "Audio Path: $AUDIO_PATH"
echo "Output Path: $OUTPUT_PATH"
echo ""

record_result() {
    local device="$1" success="$2"
    local args="--device $device"
    [[ "$DURATION" != "unknown" ]] && args="$args --duration $DURATION"
    [[ "$BITRATE" != "unknown" ]] && args="$args --bitrate $BITRATE"
    [[ -n "$RISK_LEVEL" ]] && args="$args --risk-level $RISK_LEVEL --risk-score $RISK_SCORE"
    [[ "$FILE_SIZE" != "unknown" ]] && args="$args --file-size $FILE_SIZE"
    [[ "$SAMPLE_RATE" != "unknown" ]] && args="$args --sample-rate $SAMPLE_RATE"
    [[ "$CHANNELS" != "unknown" ]] && args="$args --channels $CHANNELS"
    [[ "$CODEC" != "unknown" ]] && args="$args --codec $CODEC"
    if [[ "$success" == "true" ]]; then
        run_mode_selection record-result $args --success >/dev/null 2>&1 || true
    else
        run_mode_selection record-result $args --failure >/dev/null 2>&1 || true
    fi
}

# ------------------------------------------------- whisper.cpp transcription
# Converts to wav (16 kHz mono), VAD-gates, decodes. Prints nothing on success
# except whisper's own log. Returns 0 iff a transcript txt was produced.
run_whisper_cpp() {
    local out_prefix="$1" audio="$2"
    shift 2
    local extra=("$@")

    local wav_input="$audio"
    local ext="${audio##*.}"
    if [[ "$ext" != "wav" ]]; then
        wav_input="$TEMP_DIR/$(basename "${audio%.*}").wav"
        ffmpeg -y -i "$audio" -ar 16000 -ac 1 -c:a pcm_s16le "$wav_input" \
            >>"$ERROR_LOG" 2>&1 || return 1
    fi

    local vad_args=()
    if [[ -f "$VAD_MODEL" ]]; then
        vad_args=(-vm "$VAD_MODEL" --vad)
    else
        echo "Warning: VAD model not found at $VAD_MODEL - hallucination risk on non-speech audio" >&2
    fi

    "$WHISPER_CPP_BIN" -m "$GGML_MODEL" "${vad_args[@]}" \
        -l "$LANGUAGE" -mc 0 -bs 1 -sns \
        -otxt -of "$out_prefix" ${extra[@]+"${extra[@]}"} "$wav_input" >>"$ERROR_LOG" 2>&1 || return 1
    [[ -f "$out_prefix.txt" ]]
}

# -------------------------------------------------- openai transcription (legacy)
run_whisper_openai() {
    local device="$1"
    whisper "$AUDIO_PATH" \
        --language "$LANGUAGE" \
        --output_format txt \
        --output_dir "$TEMP_DIR" \
        --model turbo \
        --device "$device" \
        --verbose False
}

AUDIO_BASENAME=$(basename "${AUDIO_PATH%.*}")

# ------------------------------------------------------------- run the engine
set +e
CORRUPTED="false"
CPU_RETRY_PREFIX=""

if [[ "$ENGINE" == "whisper-cpp" ]]; then
    if run_whisper_cpp "$TEMP_DIR/$AUDIO_BASENAME" "$AUDIO_PATH"; then
        WHISPER_EXIT=0
    else
        WHISPER_EXIT=1
    fi
else
    TXT_FILE="$TEMP_DIR/$AUDIO_BASENAME.txt"
    if [[ "$DEVICE" == "mps" ]]; then
        run_whisper_openai mps >"$ERROR_LOG" 2>&1
        WHISPER_EXIT=$?
        if [[ $WHISPER_EXIT -ne 0 ]] || ! [[ -f "$TXT_FILE" ]]; then
            if grep -qiE "(nan|inf|ValueError|invalid values|Skipping)" "$ERROR_LOG"; then
                echo "MPS failed with tensor error, retrying with CPU..."
                run_mode_selection record-failure --failure-log "$MPS_FAILURE_LOG" || true
                record_result "mps" "false"
                ACTUAL_DEVICE="cpu"
                rm -f "$TEMP_DIR"/*.txt
                run_whisper_openai cpu
                WHISPER_EXIT=$?
            else
                cat "$ERROR_LOG" >&2
                record_result "mps" "false"
                exit 1
            fi
        fi
    else
        run_whisper_openai "$DEVICE"
        WHISPER_EXIT=$?
    fi
fi
set -e

if [[ $WHISPER_EXIT -ne 0 ]]; then
    echo "Error: Whisper transcription failed" >&2
    tail -5 "$ERROR_LOG" >&2 2>/dev/null || true
    record_result "$ACTUAL_DEVICE" "false"
    exit 1
fi

TXT_FILE="$TEMP_DIR/$AUDIO_BASENAME.txt"
[[ -f "$TXT_FILE" ]] || { echo "Error: Transcription output not found: $TXT_FILE" >&2; record_result "$ACTUAL_DEVICE" "false"; exit 1; }

# ------------------------------------------------------ quality guard + retry
if [[ "${QUALITY_GUARD:-on}" != "off" ]]; then
    if python3 "$QUALITY_GUARD_PY" "$TXT_FILE" >/dev/null 2>&1; then
        echo "Quality guard: transcript OK"
    else
        CORRUPTED="true"
        echo ""
        echo "Quality guard: TRANSCRIPT LOOKS CORRUPTED (hallucination loop):" >&2
        python3 "$QUALITY_GUARD_PY" "$TXT_FILE" --json >&2 || true
        echo ""
        if [[ "$ENGINE" == "whisper-cpp" && ! -f "${TEMP_DIR}/${AUDIO_BASENAME}-cpu.txt" ]]; then
            echo "Retrying with CPU + conservative decode settings for comparison..."
            CPU_RETRY_PREFIX="$TEMP_DIR/$AUDIO_BASENAME-cpu"
            if run_whisper_cpp "$CPU_RETRY_PREFIX" "$AUDIO_PATH" -tp 0.2 -et 0.8; then
                if python3 "$QUALITY_GUARD_PY" "$CPU_RETRY_PREFIX.txt" >/dev/null 2>&1; then
                    echo "CPU retry: transcript OK - using the CPU result"
                    TXT_FILE="$CPU_RETRY_PREFIX.txt"
                    CORRUPTED="false"
                else
                    echo "CPU retry: also corrupted - audio likely has no usable speech" >&2
                fi
            else
                echo "CPU retry: transcription failed" >&2
            fi
        fi
    fi
fi

END_TIME=$(date +%s)
ELAPSED=$((END_TIME - START_TIME))

# ------------------------------------------------------------------- template
TRANSCRIPT=$(cat "$TXT_FILE")
OUTPUT_DIR=$(dirname "$OUTPUT_PATH")
mkdir -p "$OUTPUT_DIR"

TRANSCRIPT_PATH=$(basename "$TXT_FILE")

TEMPLATE=$(cat "$TEMPLATE_FILE")
OUTPUT="$TEMPLATE"
OUTPUT="${OUTPUT//\{recording-name\}/$RECORDING_NAME}"
OUTPUT="${OUTPUT//\{recording-path\}/$AUDIO_PATH}"
OUTPUT="${OUTPUT//\{YYYY-MM-DD\}/$TODAY}"
OUTPUT="${OUTPUT//\{language\}/$LANGUAGE}"
OUTPUT="${OUTPUT//\{transcript\}/$TRANSCRIPT}"
echo "$OUTPUT" > "$OUTPUT_PATH"

# Quality metadata travels with the transcript so downstream ingest can decide
{
    echo ""
    echo "quality:"
    echo "  engine: $ENGINE"
    echo "  device: $ACTUAL_DEVICE"
    echo "  guard: $CORRUPTED"
    echo "  retry_used: $([ -n "$CPU_RETRY_PREFIX" ] && [ "$TXT_FILE" == "$CPU_RETRY_PREFIX.txt" ] && echo yes || echo no)"
} >> "$OUTPUT_PATH"

record_result "$ACTUAL_DEVICE" "true"

echo ""
echo "Transcription complete"
echo "  Time: ${ELAPSED}s"
echo "  File: $OUTPUT_PATH"
[[ "$CORRUPTED" == "true" ]] && echo "  WARNING: transcript flagged corrupted (kept for comparison - do not ingest)" && exit 3
exit 0
