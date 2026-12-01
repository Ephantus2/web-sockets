import {useEffect, useState} from "react"
import { messageService } from "./messageService"
import {X, Download} from "lucide-react"

interface AttachmentPDFProps {
    attachmentId: number;
    filename: string;
}

const AttachmentPDF = ({
    attachmentId,
    filename,
}: AttachmentPDFProps) => {
    const [pdfUrl, setPdfUrl] = useState<string | null>(null)
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(false)
    const [fullscreen, setFullscreen] = useState(false)
    const [zoom, setZoom] = useState(100)

    const handleDownload = async () => {
        try {
            const blob = await messageService.downloadAttachment(attachmentId);

            const url = URL.createObjectURL(blob);

            const link = document.createElement("a")
            link.href = url;
            link.download = filename;

            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link)

            setTimeout(() => URL.revokeObjectURL(url), 1000);
        } catch (error) {
            console.error("Failed to download PDF:", error)
        }
    }

    const handleZoomIn = () => {
        setZoom((previous) => Math.min(previous + 10, 200))
    }

    const handleZoomOut = () => {
        setZoom((previous) => Math.max(previous - 10, 50));
    };

    const handleZoomReset = () => {
        setZoom(100)
    }

    useEffect(() => {
        let objectUrl: string | null = null;
        let cancelled = false;

        const loadPDF = async () => {
            try {
                const blob = await messageService.downloadAttachment(attachmentId);
                if (cancelled) return;

                const pdfBlob = new Blob([blob], {
                    type: "application/pdf"
                });

                objectUrl = URL.createObjectURL(pdfBlob)
                setPdfUrl(objectUrl)
                

            
            } catch (error) {
                console.error("Failed to load PDF attachment:", error)
                setError(true)
            } finally {
                if (!cancelled) {
                    setLoading(false)
                }
            }
        }

        loadPDF()

        return () => {
            cancelled =true

            if (objectUrl) {
                URL.revokeObjectURL(objectUrl)
            }
        };
    }, [attachmentId])

    useEffect(() => {
        if (!fullscreen) return;

        const handleKeyDown = (event: KeyboardEvent) => {
            if (event.key === "Escape") {
                setFullscreen(false)
            }
        }

        window.addEventListener("keydown", handleKeyDown)

        return () => {
            window.removeEventListener("keydown", handleKeyDown)
        }
    }, [fullscreen])

    if (loading) {
        return (
            <div className="mt-2 rounded-lg bg-slate-700 p-4 text-sm text-slate-300">
                Loading PDF...
            </div>
        )
    }

    if (error || !pdfUrl) {
        return (
            <div className="mt-2 text-sm text-red-400">
                Unable to load PPDF: {filename}
            </div>
        )
    }

    return (
        <>

        {/* Normal pdf viewer */}
        <div className="mt-2 w-full min-w-0 max-w-full overflow-hidden rounded-lg border border-slate-600">
            <div className="flex min-w-0 max-w-full items-center gap-2 overflow-hidden bg-slate-800 p-2">
                <p className="min-w-0 flex-1 truncate text-sm text-white">
                    {filename}
                </p>
                <div
                className="flex shrink-0 items-center gap-1"
                >
                    <button
                    type="button"
                    onClick={handleZoomOut}
                    disabled={zoom <= 50}
                    title="Zoom out"
                    className="rounded bg-slate-700 px-2 py-1 text-white
                    hover:bg-slate-600 disabled:opacity-40"
                    >
                        -
                    </button>
                    <span className="min-w-10 text-center text-xs text-white">
                        {zoom}%
                    </span>
                    <button
                    type="button"
                    onClick={handleZoomIn}
                    disabled={zoom >= 200}
                    title="Zoom in"
                    className="rounded bg-slate-700 px-2 py-1 text-white hover:bg-slate-600 disabled:opacity-40"
                    >
                        +
                    </button>
                    <button
                    type="button"
                    onClick={handleZoomReset}
                    title="Reset zoom"
                    className="rounded bg-slate-700 px-2 py-1 text-xs text-white hover:bg-slate-600"
                    >
                        Reset
                    </button>
                </div>
                <button
                type="button"
                onClick={() => setFullscreen(true)}
                className="shrink-0 rounded bg-slate-700 px-3 py-1 text-xs text-white hover:bg-slate-600"
                >
                    Fullscreen
                </button>
                <button
                type="button"
                onClick={handleDownload}
                title="Download PDF"
                className="shrink-0 rounded bg-slate-700 p-2 text-white hover:bg-slate-600"
                >
                    <Download size={18}/>
                </button>
                 </div>
            <div className="h-96 w-full max-w-full overflow-auto bg-slate-800">
                <iframe
            src={pdfUrl}
            title={filename}
            className="origin-top-left bg-white"
            style={{
                width: `${10000 / zoom}%`,
                height: `${10000 / zoom}%`,
                transform: `scale(${zoom / 100})`,
                transformOrigin: "top left"
            }}
             />
            </div>
        </div>

        {/* FullScreen PDF viewer */}
        {fullscreen && (
            <div className="fixed inset-0 z-[100] flex flex-col
            bg-slate-950 p-3">
                {/* Header */}
                <div className="mb-3 flex items-center justiify-between gap-3">
                    <p className="min-w-0 truncate text-sm font-medium text-white">
                        {filename}
                    </p>
                    <div className="flex shrink-0 items-center gap-2">
                        <button
                        type="button"
                        onClick={handleZoomOut}
                        disabled={zoom <= 50}
                        className="rounded-lg bg-slate-800 px-3 py-2 text-white hover:bg-slate-700 disabled:opacity-40"
                        title="Zoom Out"
                        >
                            -
                        </button>
                        <span className="min-w-12 text-center text-sm text-white">
                            {zoom}%
                        </span>
                        <button
                        type="button"
                        onClick={handleZoomIn}
                        disabled={zoom >= 200}
                        className="rounded-lg bg-slate-800 px-3 py-2 text-xs text-white
                        hover:bg-slate-700"
                        title="Reset zoom"
                        >
                            +
                        </button>
                        <button
                        type="button"
                        onClick={handleZoomReset}
                        className="rounded-lg bg-slate-800 px-3 py-2 text-xs text-white hover:bg-slate-700"
                        title="Reset zoom"
                        >
                            Reset
                        </button>
                        <button
                        type="button"
                        onClick={handleDownload}
                        title="Download PDF"
                        className="rounded-lg bg-slate-800 p-2 text-white transition hover:bg-slate-700"
                        >
                            <Download size={20}/>
                        </button>
                        <button
                        type="button"
                        onClick={() => setFullscreen(false)}
                        title="Close fullscreen"
                        className="rounded-lg bg-slate-800 p-2 text-white transition hover:bg-slate-700"
                        >
                            <X size={24}/>
                        </button>
                    </div>
                </div>


                {/* Fullscreen PDF */}

                <div className="min-h-0 w-full flex-1 overflow-auto rounded-lg bg-slate-800">
                    <iframe
                src={pdfUrl}
                title={filename}
                className="h-full w-full origin-top-left bg-white"
                style={{
                    width: `${10000 / zoom}%`,
                    height: `${10000 / zoom}%`,
                    transform: `scale(${zoom / 100})`,
                    transformOrigin: "top left"
                }}
                 />
                </div>
            </div>
        )}
        </>
    )
}

export default AttachmentPDF