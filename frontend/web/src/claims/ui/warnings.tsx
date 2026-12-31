// What doesn't fit together or needs a look. It keeps nobody from going on.
export function Warnings({ texts }: { texts: readonly string[] }) {
  return (
    texts.length > 0 && (
      <ul aria-label="Check these" className="flex flex-col gap-1 rounded-md border p-3 text-sm">
        {texts.map((text) => (
          <li key={text}>{text}</li>
        ))}
      </ul>
    )
  );
}
