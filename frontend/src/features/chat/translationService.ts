import api from "../../api/client";

export const SUPPORTED_LANGUAGES = [
  { code: "en", name: "English" },
  { code: "sw", name: "Kiswahili" },
  { code: "fr", name: "French" },
  { code: "es", name: "Spanish" },
  { code: "de", name: "German" },
  { code: "ar", name: "Arabic" },
  { code: "pt", name: "Portuguese" },
  { code: "it", name: "Italian" },
  { code: "hi", name: "Hindi" },
  { code: "zh", name: "Chinese" },
  { code: "ja", name: "Japanese" },
] as const;

export type LanguageCode =
  (typeof SUPPORTED_LANGUAGES)[number]["code"];

export interface TranslationResponse {
  original_text: string;
  translated_text: string;
  source_language: LanguageCode;
  target_language: LanguageCode;
}

export interface TranslationPayload {
  source_language: LanguageCode;
  target_language: LanguageCode;
}

export const translationService = {
  async translateMessage(
    conversationId: number,
    messageId: number,
    payload: TranslationPayload,
  ): Promise<TranslationResponse> {
    const response = await api.post<TranslationResponse>(
      `/api/conversations/${conversationId}/messages/${messageId}/translate/`,
      payload,
    );

    return response.data;
  },
};
