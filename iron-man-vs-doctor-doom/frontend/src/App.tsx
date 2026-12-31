const shots = [
  { file: "0090_throne_room", frame: 90, title: "The throne room" },
  { file: "0188_ironman_entrance", frame: 188, title: "Through the wall" },
  { file: "0296_doom_confrontation", frame: 296, title: "The gaze from the throne" },
  { file: "0476_doom_magic", frame: 476, title: "Sorcery rising" },
  { file: "0540_ironman_repulsors", frame: 540, title: "Repulsors charging" },
  { file: "0690_final_collision", frame: 690, title: "The collision" },
];

export default function App() {
  return (
    <main className="min-h-screen bg-neutral-950 text-neutral-200 px-5 py-10">
      <div className="mx-auto max-w-5xl">
        <h1 className="text-3xl font-semibold text-white">Throne Room Confrontation</h1>
        <p className="mt-3 max-w-2xl text-neutral-400">
          Test renders from the scripted Blender 4.2 project: 1080 frames at 24 fps. These are
          CPU stills at 800×450 and 24 samples. The full animation has not been rendered.
        </p>

        <div className="mt-6 flex flex-wrap gap-3">
          <a className="rounded bg-emerald-600 px-4 py-2 font-medium text-white hover:bg-emerald-500"
             href="./throne_room_project.zip" download>
            Download project (ZIP)
          </a>
          <a className="rounded border border-neutral-700 px-4 py-2 hover:bg-neutral-900"
             href="./throne_room_commit.bundle" download>
            Download git commit (bundle)
          </a>
        </div>

        <div className="mt-8 grid gap-6 md:grid-cols-2">
          {shots.map((s) => (
            <figure key={s.frame}>
              <img className="w-full rounded" src={`./renders/${s.file}.jpg`} alt={s.title} />
              <figcaption className="mt-2 flex justify-between text-sm">
                <span>{s.title}</span>
                <span className="text-neutral-500">frame {s.frame}</span>
              </figcaption>
            </figure>
          ))}
        </div>

        <section className="mt-10">
          <h2 className="text-xl font-semibold text-white">Publish and render</h2>
          <p className="mt-2 text-neutral-400">
            The commit is not on GitHub yet. In a clone of your repository, apply the bundle and push:
          </p>
          <pre className="mt-3 overflow-x-auto rounded bg-neutral-900 p-4 text-sm">
{`git pull /path/to/throne_room_commit.bundle main
git push origin main`}
          </pre>
          <p className="mt-3 text-neutral-400">
            Then open <code>python/render_on_colab.ipynb</code> in Colab with a GPU runtime.
          </p>
        </section>
      </div>
    </main>
  );
}
