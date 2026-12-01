import axios from "axios";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export interface CustomerVoiceResponse {
  request_id: string;
  transcript: string;
  language: string;
  response: string;
  audio_base64: string | null;
  audio_mime_type: string | null;
}

export async function sendCustomerVoice(
  audioBlob: Blob,
  signal?: AbortSignal
): Promise<CustomerVoiceResponse> {
  const extension = audioBlob.type.includes("mp4")
    ? "m4a"
    : audioBlob.type.includes("ogg")
      ? "ogg"
      : "webm";

  const formData = new FormData();

  formData.append(
    "file",
    audioBlob,
    `customer_voice.${extension}`
  );

  const result = await axios.post<CustomerVoiceResponse>(
    `${API_BASE_URL}/customer/voice`,
    formData,
    { signal }
  );

  return result.data;
}