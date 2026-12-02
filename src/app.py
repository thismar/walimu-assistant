# Gradio layer: wiring only. All logic lives in app_logic.py.
import gradio as gr
from rag import BANNERS
import app_logic


def build_app(prepare_fn, backend_factories, profile, out_dir, repo_dir=None, default_backend=None):
    """backend_factories: {'label': callable returning a backend}. Each is called once, when first chosen."""
    cache = {}
    labels = list(backend_factories)
    default_backend = default_backend or labels[0]

    def get_backend(label):
        if label not in cache:
            cache[label] = backend_factories[label]()
        return cache[label]

    def on_generate(topic, grade, area, duration, learner, resources, extra, backend_label):
        form = dict(topic=topic, grade=grade, learning_area=area, duration_minutes=duration,
                    learner_context=learner, resources=resources, extra_instructions=extra)
        r = app_logic.run_request(form, prepare_fn, get_backend(backend_label), profile, out_dir, repo_dir)
        head, _, tail = r["message"].partition("\n")
        return (f"**{head}**\n{tail}", r["plan_md"], r["sources_md"], r["checks_md"], r["docx"], r["pdf"])

    with gr.Blocks(title="Walimu-Assistant") as demo:
        gr.Markdown(f"# Walimu-Assistant\n**{BANNERS[profile]}**")
        with gr.Row():
            with gr.Column(scale=1):
                topic = gr.Dropdown(app_logic.TOPIC_EXAMPLES, value=app_logic.TOPIC_EXAMPLES[0],
                                    allow_custom_value=True, label="Topic")
                grade = gr.Textbox(value="Grade 4", label="Grade")
                area = gr.Textbox(value="Mathematics", label="Learning area")
                duration = gr.Slider(10, 120, value=35, step=5, label="Lesson duration (minutes)")
                learner = gr.Textbox(label="Learner context (no names or contacts)", lines=2,
                                     placeholder="e.g. class of 40, mixed ability")
                resources = gr.Textbox(label="Available resources", lines=1)
                extra = gr.Textbox(label="Other instructions", lines=2)
                backend = gr.Radio(labels, value=default_backend, label="Generator")
                go = gr.Button("Generate lesson plan", variant="primary")
            with gr.Column(scale=2):
                status = gr.Markdown()
                with gr.Tabs():
                    with gr.Tab("Lesson plan"):
                        plan = gr.Markdown(line_breaks=True)
                    with gr.Tab("Sources"):
                        sources = gr.Markdown()
                    with gr.Tab("Checks"):
                        checks = gr.Markdown()
                with gr.Row():
                    f_docx = gr.File(label="Download DOCX (editable)", interactive=False)
                    f_pdf = gr.File(label="Download PDF", interactive=False)
        go.click(on_generate, [topic, grade, area, duration, learner, resources, extra, backend],
                 [status, plan, sources, checks, f_docx, f_pdf])
    return demo
