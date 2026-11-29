"""Meaning checks for v3 dictionary mentions, before paper-level relation extraction."""
import re


def term_reason(mention, entity_id, paper_context=None):
    """Return a review reason, or None for a supported dictionary sense."""
    term = mention.text.casefold()
    sentence = mention.sent.text.casefold()
    document = (paper_context or mention.doc.text).casefold()
    if re.search(r'https?://\S*$', mention.doc.text[:mention.start_char].casefold()):
        return "url"

    if term in {"cl", "sd", "pet", "icl"}:
        return "ambiguous_bare_acronym"
    if entity_id == "method:segment-anything-model" and term == "sam":
        if re.search(r"sharpness[\s‐‑–-]+aware", document):
            return "sharpness_aware_in_document"
        if re.search(r"s\s*parse alignment|scene[\s-]*aware feature matching|scene[\s-]*aware.*feature matching", document):
            return "other_sam_expansion"
        for definition in re.finditer(r"([\w-]+(?:\s+[\w-]+){1,9})\s*\(sam\)", document):
            if not re.search(r"segment[\s-]+anything", definition[1]):
                return "other_sam_parenthesized_expansion"
        full_name = re.search(r"segment[\s-]+anything(?:[\s-]+model)?", document)
        own_definition = re.search(r"\b(?:named|called) sam\b|\bwe (?:propose|introduce|present) sam\b", document)
        if own_definition and not full_name:
            return "unrecognized_sam_definition"
        if not full_name and not re.search(r"segmentation|masks?|\bsegment(?:s|ing)?\b|vision (?:foundation|experts?)", document):
            return "unresolved_sam_without_segmentation_context"
    if entity_id == "method:adversarial-training":
        robustness = re.search(
            r"adversarial (?:examples?|attacks?|perturbations?|robustness)|"
            r"adversarially perturbed|robustness (?:against|to) adversarial|"
            r"input perturbations?|perturbed inputs?",
            document,
        )
        if not robustness:
            return "no_adversarial_input_robustness_context"
    if entity_id == "method:direct-preference-optimization" and "dpo" in term:
        if "diverse parameters optimization" in document or "diverse parameter optimization" in document:
            return "diverse_parameters_optimization"
    if entity_id == "method:dino" and term == "dino":
        if re.search(r"grounding[\s-]+dino|detection benchmark|object detect|detector|detection transformer|denoising anchor", sentence):
            return "detector_or_ambiguous_dino"
        if not re.search(r"self.supervis|pre.train|foundation model|feature|representation|ibot|simclr|backbone|visual (?:prior|encoder)", sentence):
            return "unresolved_dino"
    if entity_id == "method:flux" and term == "flux":
        if not re.search(r"diffusion|generative model|model famil|stable diffusion|dit\b|qwen.image|image generat|text.to.image|synthesis", sentence):
            return "unresolved_flux"
        if re.search(r"augmentation tool|magnetic flux|optical flux|flux density", sentence):
            return "other_flux"
    if entity_id == "dataset:imagenet" and re.match(r"\s+VID\b", mention.doc.text[mention.end_char:], re.I):
        return "imagenet_vid_is_separate_dataset"
    if entity_id == "method:adapter":
        base = re.search(r"pre[\s-]?trained|frozen", sentence)
        insertion = re.search(r"insert|incorporat|integrat|inject|augment|equip|plug(?:ged|ging)?\s+into|attach|align|optimizing|add(?:ing|ed)?", sentence)
        if re.search(r"pretrained plug-and-play modules|appearance latents of pre-trained|during pre-training", sentence):
            return "pretraining_refers_to_other_component_or_stage"
        current = re.search(r"\bwe\b|\bour\b|(?:lightweight|trainable) adapter aligns|operates by freezing|we present", sentence)
        if not (base and insertion and current) or re.search(r"unlike existing|previous methods|for example", sentence):
            return "no_adapter_insertion_into_pretrained_model"
    if entity_id == "method:network-pruning" and term == "pruning":
        if re.search(r"(?:token|data(?:set)?|point|graph|sample) pruning|prun\w* (?:the )?(?:visual |image )?tokens?|token pruning framework", sentence):
            return "token_or_data_pruning"
        if re.search(r"(?:visual )?token pruning|pruning of (?:visual |image )?tokens", document) and not re.search(r"weight|filter|neuron|channel", sentence):
            return "token_pruning_document"
        if not re.search(r"network|channel|weight|neuron|parameter|model (?:pruning|compression)|filter pruning|layer pruning", sentence):
            return "no_network_pruning_context"
    if entity_id == "method:model-quantization" and re.fullmatch(r"quantization[\s-]aware training(?:\s*\(qat\))?", term):
        return None
    if entity_id == "method:model-quantization" and term.startswith("quantization"):
        model_target = re.search(r"weights?|activations?|parameters?|low.bit|bit.width|precision|neural network|compress\w* networks?|lower bits?|importance.guided quantization", sentence)
        token_target = re.search(r"vector quantization|codebook|tokeniz|discrete tokens|continuous tokens|vq.vae", document)
        if token_target and not model_target:
            return "token_or_vector_quantization"
        if not model_target and not re.search(r"model", sentence):
            return "no_model_quantization_context"
    if entity_id == "method:masked-autoencoder" and term == "mae" and re.search(r"absolute error|metrics? (?:such as|including)", sentence):
        return "error_metric"
    if entity_id == "task:optical-flow-estimation" and term == "optical flow":
        if re.search(r"(?:via|using|leverag\w*|derived from|priors? from|rely on|relying on|guided by|incorporat\w*) (?:fine.grained )?optical flow|optical flow (?:guidance|information|as (?:an? )?(?:input|cue|feature))|(?:input modalit|motion cue|frame interpolation|geometrical constraint|using optical flow or)", sentence):
            return "flow_as_input_feature_or_background"
        if re.search(r"video generation|generated using optical flow|discriminator to distinguish optical flow|generating (?:realistic )?optical flow datasets", sentence):
            return "flow_as_generation_signal"
        if not re.search(r"(?:estimat\w*|predict\w*|calculat\w*|produc\w*|generat\w*) (?:\w+ ){0,3}optical flow|optical flow (?:estimation|prediction|training framework|network)|(?:results on|evaluations using).*optical flow|optical flow.*(?:estimated flows|lower errors)", sentence):
            return "no_flow_estimation_claim"
        if re.match(r"(?:many recent studies|existing methods|unlike prior|prior (?:work|approaches))", sentence):
            return "flow_prior_work"
    if entity_id == "task:inpainting":
        if re.search(r"(?:under|using) (?:an? )?(?:image )?inpainting (?:guidance|model)|(?:from|using|use|adapting|by) (?:an? |a customized |an existing |a diffusion.based )?(?:video )?inpainting (?:model|network)|inpainting (?:mask|module|networks|pipelines and control)|inpainting.*geometric priors", sentence):
            return "inpainting_as_component_or_prior"
        if not re.search(r"(?:image|video|nerf) inpainting|inpainting (?:task|problem|regions|result)|(?:tasks? including|unifies|tailored for|such as|joint).*inpainting|inpainting pipeline", sentence):
            return "no_inpainting_task_context"
    return None


def imagenet_resolution(suffix):
    return re.match(r"^\s+(?:256\s*[×x]\s*256|512\s*[×x]\s*512)(?![\w×-])", suffix, re.I) is not None
