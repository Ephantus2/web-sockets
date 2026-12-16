
import { useEffect, useRef, useState } from "react";
import { ImagePlus, Video, X, Upload, Loader2 } from "lucide-react";

import { storyService } from "../services/storyService";

interface StoryUploadModalProps {
    isOpen: boolean;
    onClose: () => void;
    onUploaded: () => void;
}

const MAX_FILE_SIZE = 50 * 1024 * 1024;
const MAX_VIDEO_DURATION = 30;

const ALLOWED_TYPES = [
    "image/jpeg",
    "image/png",
    "image/webp",
    "video/mp4",
    "video/webm",
];

export default function StoryUploadModal({
    isOpen,
    onClose,
    onUploaded,
}: StoryUploadModalProps) {
    const fileInputRef = useRef<HTMLInputElement>(null);
    const videoRef = useRef<HTMLVideoElement>(null);
    const previewUrlRef = useRef<string | null>(null);

    const [file, setFile] = useState<File | null>(null);
    const [caption, setCaption] = useState("");
    const [previewUrl, setPreviewUrl] = useState("");
    const [progress, setProgress] = useState(0);
    const [uploading, setUploading] = useState(false);
    const [error, setError] = useState("");

    const isVideo = file?.type.startsWith("video/") ?? false;

    useEffect(() => {
        return () => {
            if (previewUrlRef.current) {
                URL.revokeObjectURL(previewUrlRef.current);
            }
        };
    }, []);

    useEffect(() => {
        if (!isOpen) {
            setFile(null);
            setCaption("");
            setPreviewUrl("");
            setProgress(0);
            setError("");
            setUploading(false);

            if (previewUrlRef.current) {
                URL.revokeObjectURL(previewUrlRef.current);
                previewUrlRef.current = null;
            }
        }
    }, [isOpen]);

    if (!isOpen) return null;

    const handleFileChange = (
        event: React.ChangeEvent<HTMLInputElement>
    ) => {
        const selectedFile = event.target.files?.[0];

        if (!selectedFile) return;

        setError("");

        if (!ALLOWED_TYPES.includes(selectedFile.type)) {
            setError("Choose a JPEG, PNG, WebP, MP4 or WebM file.");
            event.target.value = "";
            return;
        }

        if (selectedFile.size > MAX_FILE_SIZE) {
            setError("File size cannot exceed 50 MB.");
            event.target.value = "";
            return;
        }

        if (previewUrlRef.current) {
            URL.revokeObjectURL(previewUrlRef.current);
        }

        const url = URL.createObjectURL(selectedFile);

        previewUrlRef.current = url;
        setPreviewUrl(url);
        setFile(selectedFile);
        setProgress(0);
    };

    const handleVideoMetadata = () => {
        const video = videoRef.current;

        if (!video || !Number.isFinite(video.duration)) return;

        if (video.duration > MAX_VIDEO_DURATION) {
            setError("Videos must not exceed 30 seconds.");
            setFile(null);
            setPreviewUrl("");

            if (previewUrlRef.current) {
                URL.revokeObjectURL(previewUrlRef.current);
                previewUrlRef.current = null;
            }

            if (fileInputRef.current) {
                fileInputRef.current.value = "";
            }
        }
    };

    const handleUpload = async () => {
        if (!file || uploading) return;

        setUploading(true);
        setError("");
        setProgress(0);

        try {
            await storyService.uploadStory(
                file,
                caption.trim(),
                setProgress
            );

            onUploaded();
            onClose();
        } catch (err: unknown) {
            const message =
                typeof err === "object" &&
                err !== null &&
                "response" in err &&
                typeof err.response === "object" &&
                err.response !== null &&
                "data" in err.response &&
                typeof err.response.data === "object" &&
                err.response.data !== null &&
                "error" in err.response.data &&
                typeof err.response.data.error === "string"
                    ? err.response.data.error
                    : "Story upload failed. Please try again.";

            setError(message);
        } finally {
            setUploading(false);
        }
    };

    return (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/75 p-4">
            <div className="w-full max-w-lg overflow-hidden rounded-2xl border border-slate-700 bg-slate-950 shadow-2xl">
                <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
                    <h2 className="text-lg font-semibold text-white">
                        Create a story
                    </h2>

                    <button
                        type="button"
                        onClick={onClose}
                        disabled={uploading}
                        className="rounded-full p-2 text-slate-400 hover:bg-slate-800 hover:text-white disabled:opacity-50"
                    >
                        <X className="h-5 w-5" />
                    </button>
                </div>

                <div className="space-y-4 p-5">
                    <input
                        ref={fileInputRef}
                        type="file"
                        accept="image/jpeg,image/png,image/webp,video/mp4,video/webm"
                        onChange={handleFileChange}
                        className="hidden"
                    />

                    {!file ? (
                        <button
                            type="button"
                            onClick={() => fileInputRef.current?.click()}
                            className="flex min-h-64 w-full flex-col items-center justify-center gap-4 rounded-xl border-2 border-dashed border-slate-700 bg-slate-900 transition hover:border-cyan-500"
                        >
                            <div className="flex gap-4">
                                <ImagePlus className="h-9 w-9 text-cyan-400" />
                                <Video className="h-9 w-9 text-purple-400" />
                            </div>

                            <div className="text-center">
                                <p className="font-medium text-white">
                                    Select a photo or video
                                </p>
                                <p className="mt-1 text-xs text-slate-400">
                                    Maximum 50 MB · Videos up to 30 seconds
                                </p>
                            </div>
                        </button>
                    ) : (
                        <div className="relative flex max-h-80 justify-center overflow-hidden rounded-xl bg-black">
                            {isVideo ? (
                                <video
                                    ref={videoRef}
                                    src={previewUrl}
                                    controls
                                    onLoadedMetadata={handleVideoMetadata}
                                    className="max-h-80 max-w-full"
                                />
                            ) : (
                                <img
                                    src={previewUrl}
                                    alt="Story preview"
                                    className="max-h-80 max-w-full object-contain"
                                />
                            )}

                            <button
                                type="button"
                                onClick={() => {
                                    if (uploading) return;

                                    setFile(null);
                                    setPreviewUrl("");
                                    setError("");

                                    if (previewUrlRef.current) {
                                        URL.revokeObjectURL(previewUrlRef.current);
                                        previewUrlRef.current = null;
                                    }

                                    if (fileInputRef.current) {
                                        fileInputRef.current.value = "";
                                    }
                                }}
                                disabled={uploading}
                                className="absolute right-3 top-3 rounded-full bg-black/70 p-2 text-white hover:bg-black"
                            >
                                <X className="h-4 w-4" />
                            </button>
                        </div>
                    )}

                    <div>
                        <div className="mb-2 flex justify-between">
                            <label
                                htmlFor="story-caption"
                                className="text-sm font-medium text-slate-300"
                            >
                                Caption (optional)
                            </label>

                            <span className="text-xs text-slate-500">
                                {caption.length}/500
                            </span>
                        </div>

                        <textarea
                            id="story-caption"
                            value={caption}
                            onChange={(event) =>
                                setCaption(event.target.value.slice(0, 500))
                            }
                            maxLength={500}
                            rows={3}
                            placeholder="Write something..."
                            disabled={uploading}
                            className="w-full resize-none rounded-xl border border-slate-700 bg-slate-900 p-3 text-sm text-white outline-none placeholder:text-slate-500 focus:border-cyan-500 disabled:opacity-50"
                        />
                    </div>

                    {error && (
                        <p className="rounded-lg bg-red-500/10 p-3 text-sm text-red-400">
                            {error}
                        </p>
                    )}

                    {uploading && (
                        <div className="space-y-2">
                            <div className="flex justify-between text-xs text-slate-400">
                                <span>Uploading story...</span>
                                <span>{progress}%</span>
                            </div>

                            <div className="h-2 overflow-hidden rounded-full bg-slate-800">
                                <div
                                    className="h-full rounded-full bg-cyan-500 transition-all"
                                    style={{ width: `${progress}%` }}
                                />
                            </div>
                        </div>
                    )}

                    <button
                        type="button"
                        onClick={handleUpload}
                        disabled={!file || uploading}
                        className="flex w-full items-center justify-center gap-2 rounded-xl bg-cyan-500 px-4 py-3 font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                        {uploading ? (
                            <>
                                <Loader2 className="h-5 w-5 animate-spin" />
                                Uploading...
                            </>
                        ) : (
                            <>
                                <Upload className="h-5 w-5" />
                                Share story
                            </>
                        )}
                    </button>
                </div>
            </div>
        </div>
    );
}
