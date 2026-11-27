/** 简历标题上限。与后端 `backend/app/core/contracts.py::RESUME_TITLE_MAX` 一致：
 *  列宽、后端校验、输入框截断必须是同一个数，否则长标题会在写库时 500。 */
export const RESUME_TITLE_MAX = 100

export interface ResumeItem {
  id: number
  user_id: number
  title: string
  language: string
  resume_data: ResumeData
  template_id: string
  template_config: TemplateConfig
  /** 写入版本号：保存时原样带回，服务端据此判断有没有人在中途改过。 */
  revision?: number
  create_time?: string
  update_time?: string
}

export interface TemplateConfig {
  template_id: string
  theme_color: string
  font_family: string
  name_font_size: number
  name_font_color: string
  title_font_size: number
  title_font_color: string
  body_font_size: number
  body_font_color: string
  bg_color: string
  icon_color: string
  header_icon_color: string
  line_height: number
  page_margin_top: number
  page_margin_right: number
  page_margin_bottom: number
  page_margin_left: number
  next_page_margin_top: number
  next_page_margin_bottom: number
  section_margin_top: number
  section_margin_bottom: number
  section_title_margin_bottom: number
  show_avatar: boolean
  avatar_position: "left" | "center" | "right"
}

export interface ResumeFieldConfigItem {
  label: string
  icon?: string
  row?: number
  order?: number
  visible?: boolean
}

export interface ResumeCustomField {
  label: string
  value: string
  icon?: string
  row?: number
  order?: number
}

export interface ResumeBasics {
  name?: string
  title?: string
  phone?: string
  email?: string
  location?: string
  status?: string
  highest_degree?: string
  website?: string
  github?: string
  expected_salary?: string
  avatar?: string
  custom_fields?: ResumeCustomField[]
  field_config?: Record<string, ResumeFieldConfigItem>
  [key: string]: any
}

export interface ResumeSectionEntry {
  id?: string
  title?: string
  name?: string
  company?: string
  school?: string
  role?: string
  position?: string
  major?: string
  degree?: string
  category?: string
  start_date?: string
  end_date?: string
  date?: string
  location?: string
  tech_stack?: string
  keywords?: string[]
  description?: string
  highlights?: string[]
  [key: string]: any
}

export interface ResumeCustomSection {
  id: string
  title: string
  type?: string
  items?: ResumeSectionEntry[]
  content?: string
  [key: string]: any
}

export interface ResumeData {
  schema_version?: string
  basics: ResumeBasics
  summary: { content: string }
  education: ResumeSectionEntry[]
  skills: ResumeSectionEntry[]
  work: ResumeSectionEntry[]
  projects: ResumeSectionEntry[]
  awards: ResumeSectionEntry[]
  custom_sections: ResumeCustomSection[]
  layout: {
    section_order: string[]
    hidden_sections: string[]
    section_titles: Record<string, string>
    field_labels?: Record<string, Record<string, string>>
    language_locked?: boolean
    skills_options?: {
      show_keywords: boolean
      description_inline: boolean
    }
  }
}

export type ResumeUpdatePayload = Partial<ResumeItem> & {
  expect_revision?: number
}
