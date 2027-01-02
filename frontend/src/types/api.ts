export type Confidence = "confident" | "unsure";

export interface HealthResponse {
  status: string;
}

export interface SttResponse {
  language: string;
  text: string;
}

export interface AnswerRequest {
  question: string;
}

export interface Reference {
  question: string;
  answer: string;
  source: string;
  image: string | null;
  link: string[];
}

export interface AnswerResponse {
  confidence: Confidence;
  text_answer: string;
  duration: number;
  audio_base64: string;
  references: Reference[];
}
