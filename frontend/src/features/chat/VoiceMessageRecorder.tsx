import { useEffect, useRef, useState } from "react"
import {Mic, Square, Play, Pause, X, Send} from "lucide-react"

interface VoiceMessageRecorderProps {
    onSend: (file: File) => Promise<void>;
    disabled?: boolean;
}

const MAX_RECORDING_SECONDS = 5 * 60;

const VoiceMessageRecorder = (
    {
        onSend,
        disabled=false
    }: VoiceMessageRecorderProps
) => {

    const mediaRecorderRef = useRef<MediaRecorder | null>(null);
    const streamRef = useRef<MediaStream | null>(null)
    const chunksRef = useRef<Blob[]>([])
    const timerRef = useRef<ReturnType<typeof setInterval> | null>(null)
    const audioRef = useRef<HTMLAudioElement | null>(null)

    const [recording, setRecording] = useState(false)

    const [recordedBlob, setRecordedBlob] = useState<Blob | null>(null);
    const [previewUrl, setPreviewUrl] = useState<string | null>(null)
    const [duration, setDuration] = useState(0)
    const [playing, setPlaying] = useState(false)
    const [sending, setSending] = useState(false)
    const [error, setError] = useState<string | null>(null)

    useEffect(() => {
        if (timerRef.current) {
            clearInterval(timerRef.current);
        }

        streamRef.current?.getTracks().forEach((track) => track.stop());

        if (previewUrl) {
            URL.revokeObjectURL(previewUrl)
        }
    },[previewUrl]);

    const stopRecording = () => {
        const recorder = mediaRecorderRef.current;

        if (recorder && recorder.state !== "inactive") {
            recorder.stop()
        }

        setRecording(false)

        if (timerRef.current) {
            clearInterval(timerRef.current);

            timerRef.current = null
        }
    

    streamRef.current?.getTracks().forEach((track) => track.stop());

    streamRef.current = null
    }

    const startRecording = async () => {
        if (recording || sending || disabled) return;

        setError(null);
        setDuration(0)
        setRecordedBlob(null)
        setPreviewUrl(null)
        chunksRef.current = []

        try {
            if (!navigator.mediaDevices?.getUserMedia){
                throw new Error("Audio recording is not supported by this browser.")
            }

            const stream = await navigator.mediaDevices.getUserMedia({
                audio: true
            })

            streamRef.current = stream

            const mimeType =[
                "audio/webm;codecs=opus",
                "audio/webm",
                "audio/mp4",
            ].find((type) => MediaRecorder.isTypeSupported(type))

            if (!mimeType) {
                throw new Error("Your browser does not support a compatible audio format.");
            }

            const recorder = new MediaRecorder(stream, { mimeType });

            mediaRecorderRef.current = recorder;

            recorder.ondataavailable = (event) => {
                if (event.data.size > 0) {
                    chunksRef.current.push(event.data);
                }
            }

            recorder.onstop = () => {
                const blob = new Blob(chunksRef.current,
                    {
                        type: mimeType.split(";")[0],
                    }
                )

                if (blob.size === 0) {
                    setError("The recording was empty. Please try again.")
                    return
                }

                setRecordedBlob(blob)
                setPreviewUrl(URL.createObjectURL(blob))
            }

            recorder.start();

            setRecording(true)

            timerRef.current = setInterval(() => {
                setDuration((previous) => {
                    if (previous + 1 >= MAX_RECORDING_SECONDS) {
                        stopRecording();
                        return MAX_RECORDING_SECONDS
                    } 
                    return previous + 1
                })
            }, 1000);
        } catch (error) {
            console.error("Failed to start voice recording:", error);

            streamRef.current?.getTracks().forEach((track) => track.stop());

            streamRef.current = null;

            setRecording(false)

            setError(
                error instanceof Error
                ? error.message
                : "Could not access your microphone.",
            )
        }
    }

    const cancelRecording = () => {
        if (recording) {
            stopRecording();
        }

        setRecordedBlob(null)
        setPreviewUrl(null);
        setDuration(0);
        setPlaying(false);
        setError(null)

        chunksRef.current = [];
    };

    const sendRecording = async () => {
        if (!recordedBlob || sending) return;

        const extension = recordedBlob.type === "audio/mp4" ? "mp4" : "webm";

        const file = new File(
            [recordedBlob],
            `voice-message-${Date.now()}.${extension}`,
            {
                type: recordedBlob.type,
            },
        )

        setSending(true)
        setError(null)

        try {
            await onSend(file);
            cancelRecording()
        } catch (error) {
            console.error("Failed to send voice message:", error);

            setError(
                error instanceof Error
                ? error.message : "Could not send voice message..."
            )
        } finally {
            setSending(false)
        }
    }

    const formatDuration = (seconds: number) => {
        const minutes = Math.floor(seconds / 60);
        const remainingSeconds = seconds % 60

        return `${minutes}:${String(remainingSeconds).padStart(2, "0")}`
    }

  return (
    <div className="flex items-center gap-2">
        {!recordedBlob && !recording && (
            <button
            type="button"
            onClick={() => void startRecording()}
            disabled={disabled || sending}
            title="Record voice message"
            className="rounded-xl p-3 text-slate-400 transition
            hover:bg-slate-800 hover:text-red-400 disabled:opacity-40"
            >
                <Mic size={20} />
            </button>
        )}

        {recording && (
            <div className="flex items-center gap-2
            rounded-xl bg-slate-800 px-3 py-2">
                <span className="h-2 w-2 animate-pulse rounded-full bg-red-500" />
                <span className="text-sm text-white">
                    {formatDuration(duration)}
                </span>

                <button
                type="button"
                onClick={stopRecording}
                title="Stop Recording"
                className="rounded-lg p-2 text-red-400 hover:bg-slate-700"
                >
                    <Square size={17} />
                </button>

                <button
                type="button"
                onClick={cancelRecording}
                title="Cancel recording"
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-700 hover:text-white"
                >
                    <X size={17} />
                </button>
            </div>
        )}

        {
            recordedBlob && previewUrl && (
                <div className="flex items-center gap-2 rounded-xl bg-slate-800 px-3 py-2">
                    <audio
                    ref={audioRef}
                    src={previewUrl}
                    onEnded={() => setPlaying(false)}
                    onPause={() => setPlaying(false)}
                    onPlay={()=> setPlaying(true)}
                    className="hidden"
                     />
                    <button
                    type="button"
                    onClick={() => {
                        const audio = audioRef.current;

                        if (!audio) return;

                        if (audio.paused) {
                            void audio.play()
                        } else {
                            audio.pause
                        }
                    }}
                    title={playing ? "Pause preview" : "Play preview"}
                    className="rounded-lg p-2 text-white hover:bg-slate-700"
                    >
                        {playing ? <Pause size={18} /> : <Play size={18} />}
                    </button>

                    <span className="text-sm text-slate-300">
                        {formatDuration(duration)}
                    </span>

                    <button
                    type="button"
                    onClick={cancelRecording}
                    disabled={sending}
                    title="Discard recording"
                    className="rounded-lg p-2 text-slate-400 hover:bg-slate-700 hover:text-red-400"
                    >
                        <X size={17} />
                    </button>

                    <button
                    type="button"
                    onClick={() => void sendRecording()}
                    disabled={sending || disabled}
                    title="Send voice message"
                    className="rounded-lg bg-blue-600 p-2 text-white hover:bg-blue-500
                    disabled:opacity-40"
                    >
                        <Send size={17} />
                    </button>
                </div>
            )
        }

        {error && (
            <p className="text-xs text-red-500">
                {error}
            </p>
        )}

        
    </div>
  )
}

export default VoiceMessageRecorder