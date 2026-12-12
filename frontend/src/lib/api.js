const apiOrigin = (import.meta.env.VITE_API_ORIGIN || '').replace(/\/+$/, '')

export async function request(path, body, signal) {
  const response = await fetch(`${apiOrigin}${path}`, {
    signal,
    ...(body && {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  }).catch((error) => {
    if (error.name === 'AbortError') throw error
    throw new Error('Could not reach the ZUNO API. Check that the server is running and try again.')
  })

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = data?.detail
    const message = Array.isArray(detail)
      ? detail.map(({ msg }) => msg).join(' ')
      : detail
    throw Object.assign(new Error(message || `The ZUNO API returned an error (${response.status}).`), {
      status: response.status,
    })
  }
  if (!data) throw new Error('The ZUNO API returned an invalid response.')
  return data
}
