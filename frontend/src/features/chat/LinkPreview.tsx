import {useEffect, useState} from "react"
import linkPreviewService, {type LinkMetadata} from "../../services/linkPreviewService"
import type { MessageMention } from "./types";

type LinkPreviewProps = {
    content: string;
    mentions?: MessageMention[]
};

//  Cache requests acress message components.
// Repeat URLs share the same metadata request.

const METADATA_CACHE_TTL  = 5 * 60 * 1000; // 5 minutes
const MAX_METADATA_CACHE_ENTRIES = 100;

type CachedMetadata = {
    promise: Promise<LinkMetadata | null>;
    expiresAt: number;
}

const metadataCache = new Map<string, CachedMetadata>()

function getCachedMetadata(
    url: string
): Promise<LinkMetadata | null>{
    
    const now = Date.now();

    const cachedEntry = metadataCache.get(url);

    // Reuse metadata if the cache entry has not expired.

    if (cachedEntry && cachedEntry.expiresAt > now) {
        // Refresh its position to implement LRU eviction.

        metadataCache.delete(url);
        metadataCache.set(url, cachedEntry)

        return cachedEntry.promise;
    }

    // Remove expired entries

    if (cachedEntry) {
        metadataCache.delete(url);
    }

    const request = linkPreviewService
    .fetchMetadata(url)
    .catch((error) => {
        console.error(
            "Link metadata fetch failed:",
            error
        );

        // only remove this request if it is still the
        // current cache entry for this URL.

        if (metadataCache.get(url)?.promise === request) {
            metadataCache.delete(url);
        }

        return null;
    })

    metadataCache.set(url, {
        promise: request,
        expiresAt: now + METADATA_CACHE_TTL,
    })

    // Evict the least  recently used entry when the cache
    // exceeds its maximum capacity

    if (metadataCache.size > MAX_METADATA_CACHE_ENTRIES) {
        const oldestUrl = metadataCache.keys().next().value;

        if (oldestUrl !== undefined) {
            metadataCache.delete(oldestUrl);
        }
    }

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

function renderTextWithMentions( 
    text: string,
    mentions: MessageMention[],
){
    if (mentions.length === 0) {
        return text
    }

    const usernames = new Set(
        mentions.map((mention) => mention.username.toLowerCase())
    )

    const escapedUsername = [...usernames]
    .map((username) => username.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
    .join("|");

    if (!escapedUsername) {
        return text;
    }

    const mentionRegex = new RegExp(
        `(@(?:${escapedUsername}))(?=$|[\\s.,!?;:])`,
        "gi"
    )

    return text.split(mentionRegex).map((part, index) => {
        const username = part.slice(1).toLowerCase();

        if (part.startsWith("@") && usernames.has(username)){
            return (
                <span
                key={index}
                className="rounded bg-blue-500/20 px-1 font-semibold text-blue-400"
                >
                    {part}
                </span>
            )
        }
        return part;
    })
}

export default function LinkPreview({
    content,
    mentions = [],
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
                            {renderTextWithMentions(part, mentions)}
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
