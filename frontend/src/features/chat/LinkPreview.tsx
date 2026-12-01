type LinkPreviewProps = {
    content: string;
}

function getDomain(url: string) {
    try {
        return new URL(url).hostname.replace(/^www\./, "");
    } catch {
        return url;
    }
}

export default function LinkPreview({content}: LinkPreviewProps) {
    const urlPattern = /(https?:\/\/[^\s]+?)([.,!?;:]?)(?=\s|$)/g;

    const parts = content.split(urlPattern);

    return (
        <span className="whitespace-pre-wrap break-words">
            {parts.map((part, index) => {
                const isUrl = /^https?:\/\//.test(part);
                if (isUrl) {
                    return (
                        <span key={index} className="inline-flex flex-col">
                            <a
                            href={part}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-blue-400 underline break-all hover:text-blue-300"
                            >
                                {part}
                            </a>

                            <span className="text-xs text-gray-400">
                                {getDomain(part)}
                            </span>
                        </span>
                    )
                }

                return <span key={index}>{part}</span>
            })}

        </span>
    )
}