import architectureEn from "@/public/locales/architecture-en.json";
import architectureJa from "@/public/locales/architecture-ja.json";
import architectureKo from "@/public/locales/architecture-ko.json";
import architectureZhHans from "@/public/locales/architecture-zh-Hans.json";
import workshopEn from "@/public/locales/en.json";
import workshopJa from "@/public/locales/ja.json";
import workshopKo from "@/public/locales/ko.json";
import workshopZhHans from "@/public/locales/zh-Hans.json";

export const languageOptions = [
  { code: "en", label: "English" },
  { code: "ko", label: "한국어" },
  { code: "ja", label: "日本語" },
  { code: "zh-Hans", label: "简体中文" },
] as const;

export type Language = (typeof languageOptions)[number]["code"];
export type WorkshopCopy = typeof workshopEn;
export type ArchitectureCopy = typeof architectureEn;

export const defaultLanguage = "en";

export const locales: Record<
  Language,
  { workshop: WorkshopCopy; architecture: ArchitectureCopy }
> = {
  en: { workshop: workshopEn, architecture: architectureEn },
  ko: { workshop: workshopKo, architecture: architectureKo },
  ja: { workshop: workshopJa, architecture: architectureJa },
  "zh-Hans": { workshop: workshopZhHans, architecture: architectureZhHans },
};
