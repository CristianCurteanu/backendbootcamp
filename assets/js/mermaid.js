// Loads Mermaid only on pages that contain a diagram.
export async function initMermaid() {
  const nodes = document.querySelectorAll('pre.mermaid');
  if (!nodes.length) return;
  try {
    const { default: mermaid } = await import('https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs');
    const dark = document.documentElement.classList.contains('dark');
    mermaid.initialize({ startOnLoad: false, theme: dark ? 'dark' : 'neutral', securityLevel: 'strict' });
    await mermaid.run({ nodes });
  } catch {
    nodes.forEach((n) => n.classList.add('mermaid-failed'));
  }
}
