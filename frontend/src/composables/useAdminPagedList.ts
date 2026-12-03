import { onMounted, ref, watch, type Ref } from "vue"
import type { PageData } from "@/api/admin"
import { ADMIN_PAGE_SIZE_DEFAULT } from "@/utils/adminFormat"
import { errorMessage } from "@/utils/errorText"

export interface UseAdminPagedListOptions<T> {
  fetchPage: (page: number, pageSize: number) => Promise<PageData<T>>
  errorFallback: string
  refreshToken?: () => number | undefined
  beforeFirstLoad?: () => Promise<unknown>
  initialPageSize?: number
  autoLoad?: boolean
}

export interface UseAdminPagedListReturn<T> {
  data: Ref<PageData<T>>
  loading: Ref<boolean>
  error: Ref<string>
  pageSize: Ref<number>
  load: (page?: number) => Promise<void>
  changePageSize: (value: number) => void
}

/** 后台分页列表共用状态机：拉取、竞态丢弃、页大小切换、refreshToken 原地刷新。 */
export function useAdminPagedList<T>(options: UseAdminPagedListOptions<T>): UseAdminPagedListReturn<T> {
  const initialSize = options.initialPageSize ?? ADMIN_PAGE_SIZE_DEFAULT
  const data = ref<PageData<T>>({ items: [], total: 0, page: 1, page_size: initialSize }) as Ref<PageData<T>>
  const loading = ref(false)
  const error = ref("")
  const pageSize = ref(initialSize)

  let loadSeq = 0

  async function load(page = 1) {
    const seq = ++loadSeq
    loading.value = true
    error.value = ""
    try {
      const res = await options.fetchPage(page, pageSize.value)
      if (seq !== loadSeq) return
      data.value = res
    } catch (err: unknown) {
      if (seq !== loadSeq) return
      error.value = errorMessage(err, options.errorFallback)
    } finally {
      if (seq === loadSeq) loading.value = false
    }
  }

  function changePageSize(value: number) {
    pageSize.value = value
    load(1)
  }

  if (options.autoLoad !== false) {
    onMounted(async () => {
      if (options.beforeFirstLoad) await options.beforeFirstLoad()
      load()
    })
  }

  if (options.refreshToken) {
    watch(options.refreshToken, (value, prev) => {
      if (value !== undefined && value !== prev) load(data.value.page || 1)
    })
  }

  return { data, loading, error, pageSize, load, changePageSize }
}
