# Local Gemma backend: runs on the Colab GPU, nothing leaves the machine.
import time


def local_gemma_backend(model, processor, model_id, max_new_tokens=1600):
    import torch
    if not hasattr(model, "generate"):
        raise TypeError(f"{type(model).__name__} cannot generate text; pass the Gemma model, not the embedding model")

    def call(prompt):
        messages = [
            {"role": "system", "content": [{"type": "text", "text": prompt["system"]}]},
            {"role": "user", "content": [{"type": "text", "text": prompt["user"]}]},
        ]
        inputs = processor.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=True, return_dict=True,
            return_tensors="pt", enable_thinking=False).to(model.device)
        n_in = inputs["input_ids"].shape[1]
        t0 = time.time()
        with torch.inference_mode():
            out = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
        elapsed = time.time() - t0
        n_new = out.shape[1] - n_in
        text = processor.batch_decode(out[:, n_in:], skip_special_tokens=True)[0].strip()
        call.last = {"prompt_tokens": n_in, "new_tokens": n_new,
                     "tokens_per_s": round(n_new / elapsed, 1),
                     "hit_token_limit": n_new >= max_new_tokens}
        return {"text": text, "model": model_id, "backend": "gemma-local",
                "latency_s": round(elapsed, 1)}

    call.third_party = False
    call.last = {}
    return call
