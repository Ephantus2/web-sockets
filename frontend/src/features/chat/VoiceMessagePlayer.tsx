import { useEffect, useRef, useState } from "react";
import { Play, Pause, Loader2, Volume2 } from "lucide-react";
import { messageService } from "./messageService";

interface VoiceMessagePlayerProps {
  attachmentId: number;
  filename: string;
}

const PLAYBACK_SPEEDS = [1, 1.5, 2];

const VoiceMessagePlayer = ({
  attachmentId,
  filename,
}: VoiceMessagePlayerProps) => {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [speedIndex, setSpeedIndex] = useState(0);

  useEffect(() => {
    let objectUrl: string | null = null;
    let cancelled = false;

    const loadAudion = async () => {
      try {
        const blob = await messageService.downloadAttachment(attachmentId);

        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setAudioUrl(objectUrl);
      } catch (error) {
        console.error("Failed to load voice message:", error);

        if (!cancelled) {
          setError(true);
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };

    void loadAudion();

    return () => {
      cancelled = true;

      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [attachmentId]);

  const formatTime = (seconds: number) => {
    if (!Number.isFinite(seconds)) return "0:00";

    const minutes = Math.floor(seconds / 60);
    const remainingSeconds = Math.floor(seconds % 60);

    return `${minutes}:${String(remainingSeconds).padStart(2, "0")}`;
  };

  const togglePlayback = async () => {
    const audio = audioRef.current;

    if (!audio) return;

    if (audio.paused) {
      try {
        await audio.play();
      } catch (error) {
        console.error("Voice playback failed:", error);
        setError(true);
      }
    } else {
      audio.pause();
    }
  };

  const handleSeek = (event: React.ChangeEvent<HTMLInputElement>) => {
    const audio = audioRef.current;

    if (!audio) return;

    const newTime = Number(event.target.value);

    audio.currentTime = newTime;
    setCurrentTime(newTime);
  };

  const changePlaybackSpeed = () => {
    const nextIndex = (speedIndex + 1) % PLAYBACK_SPEEDS.length;

    setSpeedIndex(nextIndex);

    if (audioRef.current) {
      audioRef.current.playbackRate = PLAYBACK_SPEEDS[nextIndex];
    }
  };

  if (loading) {
    return (
      <div className="mt-2 flex items-center gap-3 rounded-xl bg-slte-900/60 p-3">
        <Loader2 size={20} className="animate-spin text-blue-400" />
        <span className="text-xs text-slate-400">Loading voice message...</span>
      </div>
    );
  }

  if (error || !audioUrl) {
    return (
      <div className="mt-2 rounded-xl bg-slate-900/60 p-3 text-xs text-red-400">
        Unable to play voice message: {filename}
      </div>
    );
  }
  return (
    <div className="mt-2 flex min-w-64 max-w-sm">
      <audio
        ref={audioRef}
        src={audioUrl}
        preload="metadata"
        onLoadedMetadata={(event) => {
          setDuration(event.currentTarget.duration);
        }}
        onTimeUpdate={(event) => {
            setCurrentTime(event.currentTarget.currentTime)
        }}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => {
          setPlaying(false);
          setCurrentTime(0);
        }}
        onError={() => setError(true)}
      />

      <button
        type="button"
        onClick={() => void togglePlayback()}
        aria-label={playing ? "Pause voice message" : "Play voice message"}
        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-blue-600 text-white transition
        hover:bg-blue-500"
      >
        {playing ? <Pause size={19} /> : <Play size={19} />}
      </button>

      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <Volume2 size={19} className="shrink-0 text-slate-400" />
          <input
            type="range"
            min={0}
            max={duration || 0}
            step={0.1}
            value={Math.min(currentTime, duration || 0)}
            onChange={handleSeek}
            disabled={!duration}
            aria-label="Voice message progress"
            className="h-1 min-w-0 flex-1 cursor-pointer accent-blue-500"
          />
        </div>

        <div>
            <span>{formatTime(currentTime)}</span>
            <span>{formatTime(duration)}</span>
        </div>
      </div>

      <button
      type="button"
      onClick={changePlaybackSpeed}
      title="Change playbackr speed"
      className="shrink-0 rounded-lg px-2 py-1 text-xs font-semibold text-blue-400
      transition hover:bg-slate-800"
      >
        {PLAYBACK_SPEEDS[speedIndex]}x
      </button>
    </div>
  );
};

export default VoiceMessagePlayer;
