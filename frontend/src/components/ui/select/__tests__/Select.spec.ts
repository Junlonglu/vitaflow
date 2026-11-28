import { describe, expect, it } from "vitest"
import { mount } from "@vue/test-utils"
import Select from "../Select.vue"

const options = [
  { label: "最近 24 小时", value: 24 },
  { label: "最近 7 天", value: 168 },
]

describe("Select", () => {
  it("adds default w-full when no unprefixed width class is supplied", () => {
    const plain = mount(Select, { props: { modelValue: 24, options } })
    expect(plain.find("button").classes()).toContain("w-full")

    // Responsive width (sm:w-40) must keep mobile w-full
    const responsive = mount(Select, { props: { modelValue: 24, options, class: "sm:w-40" } })
    const cls = responsive.find("button").classes()
    expect(cls).toContain("w-full")
    expect(cls).toContain("sm:w-40")
  })

  it("omits default w-full when an explicit unprefixed width class is supplied", () => {
    for (const widthClass of ["h-10 w-40", "w-auto px-2", "!w-[104px]"]) {
      const wrapper = mount(Select, { props: { modelValue: 24, options, class: widthClass } })
      expect(wrapper.find("button").classes()).not.toContain("w-full")
    }
  })

  it("applies matching sm/md typography classes on the trigger", () => {
    const sm = mount(Select, { props: { modelValue: 24, options, size: "sm", ghost: true } })
    expect(sm.find("button").classes()).toContain("text-[13px]")

    const md = mount(Select, { props: { modelValue: 24, options } })
    expect(md.find("button").classes()).toContain("text-sm")
  })
})
