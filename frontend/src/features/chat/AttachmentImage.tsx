import {useEffect, useState} from "react"
import { messageService } from "./messageService"
import { X, Download } from "lucide-react"

interface AttachmentImageProps {
    attachmentId: number;
    filename: string;
}

const AttachmentImage = (
    {
        attachmentId,
        filename
    }: AttachmentImageProps
) => {
    const [imageUrl, setImageUrl] = useState<string | null>(null);
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState(false)
    const [lightboxOpen, setLightboxOpen] = useState(false)

    useEffect(() => {
        let objectUrl: string | null = null;
        let cancelled = false;

        const loadImage = async () => {
            try {
                const blob = await messageService.downloadAttachment(attachmentId)

                if (cancelled) return;

                objectUrl = URL.createObjectURL(blob)
                setImageUrl(objectUrl);

            } catch (error) {
                console.error("Failed to load image attachment:", error);
                setError(true)
            } finally {
                if (!cancelled) {
                    setLoading(false);
                }
            }
        };

        loadImage();

        return () => {
            cancelled = true;

            if (objectUrl) {
                URL.revokeObjectURL(objectUrl);
            }
        }
    }, [attachmentId]);

    useEffect(() => {
            if (!lightboxOpen) return;

            const handleKeyDown = (event: KeyboardEvent) => {
                if (event.key === "Escape") {
                    setLightboxOpen(false)
                }
            };

            window.addEventListener("keydown", handleKeyDown);

            return () => {
                window.removeEventListener("keydown", handleKeyDown)
            };
        }, [lightboxOpen])

    if (loading) {
        return (
            <div className="mt-2 rounded-lg bg-slate-700 p-4 text-sm text-slate-300">
                Loading image...
            </div>
        )
    }

    if (error || !imageUrl) {
        return (
            <div className="mt-2 text-sm text-red-400">
                Unable to load image: {filename}
            </div>
        )
    }

    

    return (
        <>
        <img
        src={imageUrl}
        alt={filename}
        onClick={() => setLightboxOpen(true)}
        className="mt-2 max-h-72 max-w-full cursor-zoom-in rounded-lg object-contain"
         />

         {lightboxOpen && (
            <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/90 p-4"
            onClick={() => setLightboxOpen(false)}
            >
                <button
                type="button"
                onClick={() => setLightboxOpen(false)}
                className="absolute right-4 top-4 rounded-full bg-slate-800 p-2 text-white hover:bg-slate-700"
                >
                    <X size={24}/>
                </button>

                <button
                type="button"
                onClick = {async (event) => {
                    event.stopPropagation();

                    try{
                        const blob = await messageService.downloadAttachment(attachmentId)
                        const url = URL.createObjectURL(blob)

                        const link = document.createElement("a")
                        link.href = url;
                        link.download = filename
                        document.body.appendChild(link)
                        link.click();
                        document.body.removeChild(link);

                        setTimeout(() => URL.revokeObjectURL(url), 1000)
                    } catch (error) {
                        console.error("Failed to download image:", error)
                    }
                }}
                className="absolute right-16 top-4 rounded-full bg-slate-800 p-2 text-white hover:bg-slate-700"
                >
                    <Download size={24} />
                </button>

                <img
                src={imageUrl}
                alt={filename}
                onClick={(event) => event.stopPropagation()}
                className="max-h-[90vh] max-w-[90vw] object-contain"
                 />
            </div>
         )}
        </>
    )
}

export default AttachmentImage