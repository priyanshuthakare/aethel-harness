export function Scene() {
  return (
    <section className="scene">
      <div className="scene__body" style={{ width: "min(640px, 92%)" }}>
        <figure className="demo" data-reveal>
          <img
            src="/desktop.png"
            width={1221}
            height={870}
            alt="Aethel desktop app with thread sidebar and a new conversation"
          />
        </figure>
      </div>
    </section>
  );
}
