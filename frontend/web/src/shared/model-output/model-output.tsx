import Markdown, { type Components } from "react-markdown";

// Rules for rendering untrusted model output (#34 §6), tested by the
// hostile-output test next to this file.
// - `skipHtml`: raw HTML in the markdown is dropped, never parsed (no rehype-raw).
// - Only `https:` URLs survive; any other scheme (javascript:, data:, http:) is removed.
// - Images never load: an injected image URL would leak data the moment it renders.
const components: Components = {
  a: function SafeLink({ href, children }) {
    if (href === undefined) {
      return <span>{children}</span>;
    }
    return (
      <a href={href} target="_blank" rel="noopener noreferrer">
        {children}
      </a>
    );
  },
  img: function ImageAsText({ alt }) {
    return <span>{alt}</span>;
  },
};

function httpsOnly(url: string): string | undefined {
  return URL.canParse(url) && new URL(url).protocol === "https:" ? url : undefined;
}

export function ModelOutput({ text }: { text: string }) {
  return (
    <Markdown skipHtml urlTransform={httpsOnly} components={components}>
      {text}
    </Markdown>
  );
}
