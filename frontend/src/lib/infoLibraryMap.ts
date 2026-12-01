export const SECTION_KIND_MAP: Record<string, string> = {
  basics: "basic",
  education: "education",
  skills: "skill",
  work: "work",
  projects: "project",
  awards: "award",
}

export const PRESET_KIND_MAP: Record<string, string> = {
  internships: "internship",
  certifications: "certificate",
  languages: "language",
  training: "training",
  competitions: "competition",
  campus: "campus",
  publications: "publication",
  social_practice: "volunteer",
}

export function resolveInfoLibraryKind(sectionKey: string, presetType?: string): string {
  if (sectionKey.startsWith("custom_")) {
    return (presetType && PRESET_KIND_MAP[presetType]) || "custom"
  }
  return SECTION_KIND_MAP[sectionKey] || ""
}
