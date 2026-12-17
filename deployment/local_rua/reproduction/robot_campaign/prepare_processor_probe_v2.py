from pathlib import Path


def main():
    directory = Path(__file__).resolve().parent
    source = (directory / "probe_fast_processor.sh").read_text("utf-8")
    source = source.replace("fast_processor_probe_v1", "fast_processor_probe_v2")
    before = " inputs=processor.apply_chat_template("
    if source.count(before) != 1:
        raise ValueError("probe_transform_not_exact")
    source = source.replace(
        before,
        """ rendered={}
 for thinking in [False,True]:
  text=processor.apply_chat_template(messages,tools=tools,enable_thinking=thinking,add_generation_prompt=True,tokenize=False)
  rendered[str(thinking)]={'suffix':text[-120:],'sha256':hashlib.sha256(text.encode()).hexdigest()}
 report['rendered_templates']=rendered
""" + before,
    )
    source = source.replace(
        " report.update(status='passed'",
        """ decoded=processor.tokenizer.decode(inputs['input_ids'][0],skip_special_tokens=False)
 report['tokenized_suffix']=decoded[-120:]
 report['no_thinking_suffix_verified']=decoded.endswith('<think>\\n\\n</think>\\n\\n')
 if not report['no_thinking_suffix_verified']:
  raise ValueError('enable_thinking_false_not_effective')
 report.update(status='passed'""",
    )
    out = directory.parents[3] / "runs/A_robot_campaign_20261212_v1/probe_fast_processor_v2.sh"
    out.write_text(source, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
