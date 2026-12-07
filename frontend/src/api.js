export async function api(path, method = 'GET', body) {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail
    throw new Error(
      Array.isArray(detail)
        ? detail.map((d) => `${d.loc.at(-1)}: ${d.msg}`).join('; ')
        : detail || `Request failed (${response.status})`,
    )
  }
  return response.status === 204 ? null : response.json()
}
