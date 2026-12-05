export default function SectionIntro({ section, title, description, children }) {
  return <header className="pr-intro">
    <div>
      <span className="pr-eyebrow">WALLO &amp; LILY · {section}</span>
      <h2>{title}</h2>
      <p>{description}</p>
    </div>
    {children}
  </header>
}
