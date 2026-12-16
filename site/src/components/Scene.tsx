export function Scene() {
  return (
    <section className="scene">
      <div className="scene__body" style={{ width: "min(640px, 92%)" }}>
        <figure className="demo" data-reveal>
          <img
            src="/desktop.png"
            width={1372}
            height={971}
            alt="Aethel Windows desktop app on a new thread"
          />
        </figure>
      </div>
    </section>
  );
}
