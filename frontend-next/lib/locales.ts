import architectureEn from "@/public/locales/architecture-en.json";
import architectureKo from "@/public/locales/architecture-ko.json";
import workshopEn from "@/public/locales/en.json";
import workshopKo from "@/public/locales/ko.json";

export const languageOptions = [
  { code: "en", label: "English" },
  { code: "ko", label: "한국어" },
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
};
