import api from "../api/client";

export interface LinkMetadata {
    title: string | null;
    description: string | null;
    image: string | null;
    site_name: string | null;
}

const linkPreviewService = {
    async fetchMetadata(
        url: string,
        signal?: AbortSignal
    ): Promise<LinkMetadata> {
        const response = await api.post<LinkMetadata>(
            "/api/link-preview/",
            { url },
            { signal }
        );

        return response.data
    },
};

export default linkPreviewService