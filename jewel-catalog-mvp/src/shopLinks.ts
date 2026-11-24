export function shopPreviewUrl(category = '', productId = '') {
  const params = new URLSearchParams()
  if (category) params.set('category', category)
  if (productId) params.set('highlight', productId)
  const query = params.toString()
  return '/business/preview' + (query ? '?' + query : '') + (productId ? '#piece-' + productId : category ? '#catalog' : '')
}
