import { useCallback, useEffect, useRef, useState } from "react";
import { AlertCircle, Loader2, RotateCcw, Square, Volume2 } from "lucide-react";
import { toFriendlyError } from "@/services/api";
import { synthesizeSpeech } from "@/services/tutorService";
import { languageOptionFor, type LanguageCode, type SpeechRequest } from "@/types";
import { cn } from "@/utils/cn";

// Reuse synthesized audio across cards and repeated Listen clicks for the same
// (language, explanation, example, follow-up) combination.
const MAX_CACHED_BLOBS = 32;
const blobCache = new Map<string, Blob>();
const inflight = new Map<string, Promise<Blob>>();

function rememberBlob(key: string, blob: Blob) {
  blobCache.set(key, blob);
  while (blobCache.size > MAX_CACHED_BLOBS) {
    const oldest = blobCache.keys().next().value;
    if (oldest === undefined) break;
    blobCache.delete(oldest);
  }
}

function base64ToBlob(base64: string, mimeType: string): Blob {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return new Blob([bytes], { type: mimeType || "audio/wav" });
}

function fetchSpeechBlob(
  key: string,
  payload: SpeechRequest,
  forceRefresh = false,
): Promise<Blob> {
  if (!forceRefresh) {
    const cached = blobCache.get(key);
    if (cached) return Promise.resolve(cached);
    const pending = inflight.get(key);
    if (pending) return pending;
  }

  const request = synthesizeSpeech(payload)
    .then((res) => {
      const blob = base64ToBlob(res.audio_base64, res.mime_type);
      rememberBlob(key, blob);
      return blob;
    })
    .finally(() => {
      inflight.delete(key);
    });

  inflight.set(key, request);
  return request;
}

interface ListenButtonProps {
  language?: string | null;
  explanation: string;
  example?: string;
  followUpQuestion?: string;
  className?: string;
}

export function ListenButton({
  language,
  explanation,
  example = "",
  followUpQuestion = "",
  className,
}: ListenButtonProps) {
  // response.language is the language actually delivered on screen; if a
  // translation fell back to English, Listen must read it in English too.
  const langOption = languageOptionFor(language);
  const langCode: LanguageCode = langOption.code;

  const [loading, setLoading] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastFailedKey, setLastFailedKey] = useState<string | null>(null);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const urlRef = useRef<string | null>(null);
  const requestIdRef = useRef(0);

  const cacheKey = JSON.stringify({
    language: langCode,
    explanation,
    example,
    followUpQuestion,
  });

  const releaseAudio = useCallback(() => {
    const audio = audioRef.current;
    if (audio) {
      audio.onended = null;
      audio.onerror = null;
      audio.pause();
      audio.removeAttribute("src");
      audio.load();
      audioRef.current = null;
    }
    if (urlRef.current) {
      URL.revokeObjectURL(urlRef.current);
      urlRef.current = null;
    }
  }, []);

  // Reset playback when the explanation content changes.
  useEffect(() => {
    requestIdRef.current += 1;
    releaseAudio();
    setPlaying(false);
    setLoading(false);
    setError(null);
    return () => {
      requestIdRef.current += 1;
      releaseAudio();
    };
  }, [cacheKey, releaseAudio]);

  function stopPlayback() {
    const audio = audioRef.current;
    if (audio) {
      audio.pause();
      audio.currentTime = 0;
    }
    setPlaying(false);
  }

  async function startPlayback(forceRefresh = false) {
    setError(null);

    // Reuse an already-loaded element (e.g. after Stop) without any network call.
    const currentAudio = audioRef.current;
    if (!forceRefresh && currentAudio && urlRef.current) {
      try {
        currentAudio.currentTime = 0;
        await currentAudio.play();
        setPlaying(true);
        return;
      } catch {
        releaseAudio();
      }
    }

    const reqId = ++requestIdRef.current;
    setLoading(true);
    try {
      const payload: SpeechRequest = {
        language: langCode,
        explanation,
        example: example || undefined,
        follow_up_question: followUpQuestion || undefined,
      };
      const blob = await fetchSpeechBlob(cacheKey, payload, forceRefresh);
      if (requestIdRef.current !== reqId) return;

      releaseAudio();
      const url = URL.createObjectURL(blob);
      urlRef.current = url;
      const audio = new Audio(url);
      audioRef.current = audio;
      audio.onended = () => {
        setPlaying(false);
        audio.currentTime = 0;
      };
      audio.onerror = () => {
        setPlaying(false);
        setError("The audio file could not be played. Please retry.");
      };

      await audio.play();
      if (requestIdRef.current !== reqId) {
        audio.pause();
        return;
      }
      setPlaying(true);
    } catch (err) {
      if (requestIdRef.current === reqId) {
        releaseAudio();
        setLastFailedKey(cacheKey);
        if (err instanceof DOMException && err.name === "NotAllowedError") {
          setError("Your browser blocked audio playback. Please click Listen again.");
        } else {
          setError(toFriendlyError(err));
        }
      }
    } finally {
      if (requestIdRef.current === reqId) {
        setLoading(false);
      }
    }
  }

  function handleRetry() {
    const forceRefresh = lastFailedKey !== cacheKey || blobCache.has(cacheKey) === false;
    void startPlayback(forceRefresh);
  }

  return (
    <div className={cn("flex flex-col items-start gap-2", className)}>
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => (playing ? stopPlayback() : void startPlayback())}
          disabled={loading}
          aria-pressed={playing}
          aria-label={playing ? "Stop listening to explanation" : "Listen to explanation"}
          title="Read the explanation and example aloud with Sarvam Bulbul (code blocks and URLs are skipped)"
          className={cn(
            "inline-flex h-8 items-center justify-center gap-1.5 rounded-xl px-3 text-xs font-medium transition-all",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-1",
            "disabled:pointer-events-none disabled:opacity-70",
            playing
              ? "bg-brand-600 text-white shadow-sm hover:bg-brand-700"
              : "bg-white text-ink-800 ring-1 ring-inset ring-ink-200 hover:bg-ink-50",
          )}
        >
          {loading ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
              Preparing voice…
            </>
          ) : playing ? (
            <>
              <Square className="h-3 w-3 fill-current" aria-hidden />
              Stop
            </>
          ) : (
            <>
              <Volume2 className="h-3.5 w-3.5" aria-hidden />
              Listen
            </>
          )}
        </button>

        {!playing && !loading ? (
          <span className="text-[11px] text-ink-400">
            Bulbul voice · {langOption.nativeName}
          </span>
        ) : playing ? (
          <span className="flex items-center gap-1.5 text-[11px] font-medium text-brand-700">
            <span className="h-1.5 w-1.5 animate-ping rounded-full bg-brand-500" />
            Playing in {langOption.nativeName}
          </span>
        ) : null}
      </div>

      {error ? (
        <div
          role="alert"
          className="flex flex-wrap items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700"
        >
          <AlertCircle className="h-3.5 w-3.5 shrink-0 text-rose-600" aria-hidden />
          <span className="max-w-md">{error}</span>
          <button
            type="button"
            onClick={handleRetry}
            className="inline-flex items-center gap-1 rounded-lg bg-white px-2 py-1 font-medium text-rose-700 ring-1 ring-inset ring-rose-200 transition hover:bg-rose-100"
          >
            <RotateCcw className="h-3 w-3" aria-hidden />
            Retry
          </button>
        </div>
      ) : null}
    </div>
  );
}
