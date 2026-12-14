import Link from "next/link";

const actions = [
  { title: "I lost something", description: "Create a private report and get notified when a likely match appears.", href: "/report-lost", label: "Report a lost item" },
  { title: "I found something", description: "Share a vague public listing without exposing identifying details.", href: "/report-found", label: "Report a found item" },
  { title: "Track a match", description: "Review explainable matches and verify ownership before arranging a handover.", href: "/matches", label: "View my matches" },
];

export default function Home() {
  return (
    <>
      <section className="hero">
        <p className="eyebrow">A thoughtful way back</p>
        <h1>Lost something?<br /><span>Let’s find its way home.</span></h1>
        <p className="hero-copy">FindIt helps owners and finders connect without putting private details or personal contact information on public display.</p>
        <div className="button-row">
          <Link className="button button-primary" href="/signup">Get started</Link>
          <Link className="button button-secondary" href="/dashboard">Open dashboard</Link>
        </div>
      </section>
      <section className="card-grid" aria-label="Get started">
        {actions.map((action) => (
          <article className="card action-card" key={action.title}>
            <h2>{action.title}</h2>
            <p>{action.description}</p>
            <Link className="text-link" href={action.href}>{action.label} <span aria-hidden="true">→</span></Link>
          </article>
        ))}
      </section>
      <aside className="notice">
        <strong>Your safety comes first.</strong>
        <span>Proof details stay private, chat is in-app, and handovers should happen in a well-lit public place.</span>
      </aside>
    </>
  );
}
