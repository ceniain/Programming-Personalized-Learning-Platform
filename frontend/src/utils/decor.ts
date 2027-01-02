/** 全站装饰插画显示开关：关闭时在根节点加 hide-decor，CSS 隐藏 aria-hidden 的装饰图。 */
export function applyDecorPref(show: boolean) {
  document.documentElement.classList.toggle('hide-decor', !show)
}
