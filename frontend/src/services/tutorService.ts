import { api } from "./api";
import type {
  SpeechRequest,
  SpeechResponse,
  TutorExplainInput,
  TutorHistoryItem,
  TutorResponse,
} from "@/types";

// Multilingual tutoring can include question translation, a Sarvam chat call,
// and Mayura translation of all fields; allow extra headroom over 60s.
export async function askTutor(
  input: TutorExplainInput,
): Promise<TutorResponse> {
  const { data } = await api.post<TutorResponse>("/tutor/explain", input, {
    timeout: 90_000,
  });
  return data;
}

export async function synthesizeSpeech(
  input: SpeechRequest,
): Promise<SpeechResponse> {
  const { data } = await api.post<SpeechResponse>("/tutor/speech", input, {
    timeout: 90_000,
  });
  return data;
}

export async function getTutorHistory(
  learnerId: number,
): Promise<TutorHistoryItem[]> {
  const { data } = await api.get<{ sessions: TutorHistoryItem[] }>(
    `/tutor/${learnerId}/history`,
  );
  return data.sessions;
}
