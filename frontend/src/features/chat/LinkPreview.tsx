import {useEffect, useState} from "react"
import linkPreviewService, {type LinkMetadata} from "../../services/linkPreviewService"

type LinkPreviewProps = {
    content: string
};

//  Cache requests acress message components.
// Repeat URLs share the same metadata request.

const metadataCache = new Map<string, Promise<LinkMetadata | null>>();

function getCachedMetadata(
    url: string
): Promise<LinkMetadata | null> {
    const cachedRequest = metadataCache.get(url)

    if (cachedRequest) {
        return cachedRequest
    }

    const request = linkPreviewService
    .fetchMetadata(url)
    .catch((error) => {
        console.error(
            "Link metadata fetch failed:",
            error
        );

        // Allow a retry later attempt if this request failed.

        metadataCache.delete(url);

        return null
    });

    metadataCache.set(url, request);

    return request
}

function getDomain(url: string): string {
    try {
        return new URL(url)
        .hostname
        .replace(/^www\./, "");
    } catch {
        return url
    }
}

function extractUrls(content: string): string[] {
    const matches = content.match(/https?:\/\/[^\s<>"']+/g) ?? [];

    return matches.map((url) => 
    url.replace(/[.,!?;:)]+$/, ""))
}

export default function LinkPreview({
    content,
}: LinkPreviewProps) {
    const urls = extractUrls(content);

    // Match the composer behaviour: preview the first URL.

    const previewUrl = urls[0] ?? null;

    const [metadata, setMetadata] = useState<LinkMetadata | null>(null)

    const [imageFailed, setImageFailed] = useState(false)

    useEffect(() => {
        let active = true;
        setMetadata(null)
        setImageFailed(false)

        if (!previewUrl) {
            return () => {
                active = false
            }
        }

        getCachedMetadata(previewUrl).then((result) => {
            if (active) {
                setMetadata(result)
            }
        });

        return () => {
            active = false
        }
    }, [previewUrl])

    const parts = content.split(/(https?:\/\/[^\s<>"']+?)([.,!?;:]?)(?=\s|$)/g);

    return (
        <div className="whitespace-pre-wrap break-words">
            <div>
                {parts.map((part, index) => {
                    const isUrl = /^https?:\/\//.test(part)

                    if (isUrl) {
                        return(
                            <span
                            key={index}
                            className="inline-flex flex-col"
                            >
                                <a
                                href={part}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="break-all text-blue-400 underline
                                hver:text-blue-300"
                                >
                                    {part}
                                </a>

                                <span className="text-xs text-gray-400">
                                    {getDomain(part)}
                                </span>
                            </span>
                        )
                    }

                    return (
                        <span key={index}>
                            {part}
                        </span>
                    )
                })}
            </div>

            {previewUrl && metadata && (
                <a
                href={previewUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-3 flex max-w-md flex-col overflow-hidden
                rounded-xl border border-slate-700 bg-slate-800 transition hover:bg-slate-700"
                >
                    {metadata.image && !imageFailed && (
                        <img
                        src={metadata.image}
                        alt=""
                        loading="lazy"
                        referrerPolicy="no-referrer"
                        onError={() => setImageFailed(true)}
                        className="max-h-56 w-full object-cover"
                         />
                    )}

                    <div className="flex flex-col gap-1 p-3">
                        <p className="truncate text-xs font-medium text-slate-400">
                            {metadata.site_name || getDomain(previewUrl)}
                        </p>
                        <p className="line-clamp-2 text-sm font-semibold text-white">
                            {metadata.title || getDomain(previewUrl)}
                        </p>

                        {metadata.description && (
                            <p className="line-clamp-3 text-xs text-slate-400">
                                {metadata.description}
                            </p>
                        )}
                    </div>
                </a>
            )}
        </div>
    )
}
