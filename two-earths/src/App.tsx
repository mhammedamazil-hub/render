const shots: [string, [string, string][]][] = [
  ["Space approach and camera roll", [["0001", "Two Earths"], ["0060", "Left-to-right approach"], ["0170", "Rolling during the dive"]]],
  ["Mountain worlds", [["0292", "Reference composition (matched in 3D)"], ["0430", "Worlds closing"], ["0540", "Push to the mountain edge"]]],
  ["Live action, 6 seconds", [["0577", "First frame"], ["0610", "Holding"], ["0648", "Forced to one knee"], ["0696", "Hands meet the massif"], ["0720", "End of the 6 s"]]],
  ["Pullback", [["0740", "Pullback begins"], ["0820", "Back through the valley"], ["0880", "Leaving the atmosphere"]]],
  ["Collision", [["0975", "Both Earths"], ["1058", "Initial impact"], ["1180", "Break-up"], ["1344", "Final debris"]]],
];

const limits = [
  "Looks like good CG, not yet photographic: smooth meadows, simple trees.",
  "Inverted range is busier than your photo; steep faces show vertical smearing.",
  "Performer is softer and darker than the CG (360×640, dim source); cast shadow is weak.",
  "Destruction is keyframed shards, not a physics or fluid simulation.",
  "Motion between these frames has not been reviewed as video.",
];

export default function App() {
  return (
    <main className="min-h-screen bg-neutral-950 px-5 py-10 text-neutral-200">
      <div className="mx-auto max-w-6xl">
        <h1 className="text-3xl font-light tracking-[0.3em] text-white">TWO EARTHS: INCURSION</h1>
        <p className="mt-3 max-w-3xl text-neutral-400">
          Quality-control frames rendered in Blender 5.2.6 Cycles at low test settings (640×360, 8 samples; the reference
          frame at 960×540). The full 1344-frame animation has not been rendered. The Blender project and SheepIt ZIP are
          in the project's <code className="text-neutral-200">python/</code> folder.
        </p>
        {shots.map(([title, frames]) => (
          <section key={title} className="mt-10">
            <h2 className="mb-3 text-lg text-white">{title}</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              {frames.map(([f, label]) => (
                <figure key={f}>
                  <a href={`./frames/${f}.jpg`} target="_blank" rel="noreferrer">
                    <img src={`./frames/${f}.jpg`} alt={label} loading="lazy" className="aspect-video w-full bg-black" />
                  </a>
                  <figcaption className="mt-1 text-sm text-neutral-400">
                    Frame {Number(f)} · {label}
                  </figcaption>
                </figure>
              ))}
            </div>
          </section>
        ))}
        <section className="mt-12 border-t border-neutral-800 pt-6">
          <h2 className="mb-2 text-lg text-white">Known limitations</h2>
          <ul className="list-disc space-y-1 pl-5 text-sm text-neutral-400">
            {limits.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </section>
      </div>
    </main>
  );
}
