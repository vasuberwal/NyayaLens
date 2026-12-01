"""Optional multilingual XLM-R paired regression model."""
def build_model(backbone="FacebookAI/xlm-roberta-base"):
    try:
        import torch
        from torch import nn
        from transformers import AutoModel
    except ImportError as e: raise RuntimeError("Install backend[ml] to load/train the transformer") from e
    class LegalCrossEncoder(nn.Module):
        def __init__(self):
            super().__init__(); self.encoder=AutoModel.from_pretrained(backbone); self.dropout=nn.Dropout(.1); self.regressor=nn.Linear(self.encoder.config.hidden_size,1)
        def forward(self,input_ids,attention_mask,token_type_ids=None):
            h=self.encoder(input_ids=input_ids,attention_mask=attention_mask).last_hidden_state[:,0]
            return 1+9*torch.sigmoid(self.regressor(self.dropout(h)).squeeze(-1))
    return LegalCrossEncoder()
