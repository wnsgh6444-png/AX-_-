"""Two-domain hybrid retrieval with transparent metadata scoring.

Baseline: symptom-only character TF-IDF. Hybrid: character TF-IDF + domain
metadata + context tags + numerical readings. Optional semantic_hybrid mode uses
an explicitly configured *local* sentence-transformers model. NO implicit download.
The numbers are ranking heuristics, never posterior failure probabilities.
"""
from __future__ import annotations
import math
import os
import re
from dataclasses import dataclass
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from .models import SourceRecord, TroubleInput


def norm(s: str) -> str:
    return re.sub(r'[^0-9a-z가-힣]+', '', (s or '').casefold())


def compatible(query: str, record: str) -> bool | None:
    if not query or not record:
        return None
    a,b=norm(query),norm(record)
    return (a in b or b in a) if a and b else None


def record_text(r: SourceRecord) -> str:
    return ' '.join([r.symptom,r.observations,r.conditions,r.quality,r.alarm,
                     r.configuration,r.equipment,r.process,r.product_grade,
                     ' '.join(r.context_tags)])


def query_text(q: TroubleInput) -> str:
    return ' '.join([q.symptom,q.observations,q.feedback,q.conditions,q.quality,
                     q.alarm,q.configuration,q.equipment,q.process,q.product_grade,
                     ' '.join(q.context_tags)])


def tag_similarity(a: list[str], b: list[str]) -> float | None:
    if not a or not b:
        return None
    x,y=set(a),set(b)
    return len(x&y)/len(x|y)


def metric_similarity(a: dict[str,float], b: dict[str,float]) -> float | None:
    names=a.keys() & b.keys()
    if not names:
        return None
    # Distance in same-named canonical units; scales are demonstrative only.
    return sum(math.exp(-abs(a[k]-b[k])/max(abs(b[k])*.20, .5)) for k in names)/len(names)

@dataclass
class Hit:
    record: SourceRecord
    score: float
    reasons: list[str]

class Retriever:
    def __init__(self, records: list[SourceRecord]):
        self.records=[r for r in records if r.verification != 'unverified']
        self.vectorizer=TfidfVectorizer(analyzer='char',ngram_range=(2,4),sublinear_tf=True)
        corpus=[record_text(r) for r in self.records] or ['자료 없음']
        self.vectors=self.vectorizer.fit_transform(corpus)
        self._semantic_model=None
        self._semantic_vectors=None
        self._semantic_path=None

    def _ensure_semantic(self):
        path=os.getenv('EMBEDDING_MODEL_PATH','').strip()
        if not path:
            raise ValueError('semantic_hybrid 사용 시 EMBEDDING_MODEL_PATH에 로컬 모델 폴더를 지정하세요.')
        if self._semantic_path==path and self._semantic_vectors is not None:
            return
        from sentence_transformers import SentenceTransformer
        import numpy as np
        model=SentenceTransformer(path,local_files_only=True)
        embeddings=model.encode([record_text(r) for r in self.records],
                                convert_to_numpy=True,normalize_embeddings=True)
        self._semantic_model=model
        self._semantic_vectors=np.asarray(embeddings)
        self._semantic_path=path

    def search(self,q: TroubleInput,mode: str='hybrid',k: int=12) -> list[Hit]:
        if mode not in ('baseline','hybrid','semantic_hybrid'):
            raise ValueError(f'지원하지 않는 검색 모드: {mode}')
        if not self.records or not query_text(q).strip():
            return []
        eligible=[i for i,r in enumerate(self.records) if r.domain==q.domain]
        if not eligible:
            return []
        text=' '.join([q.symptom,q.alarm]) if mode=='baseline' else query_text(q)
        similarities=cosine_similarity(self.vectorizer.transform([text]),self.vectors)[0]
        if mode=='semantic_hybrid':
            self._ensure_semantic()
            semantic_q=self._semantic_model.encode([query_text(q)],convert_to_numpy=True,normalize_embeddings=True)[0]
            semantic_sim=(self._semantic_vectors @ semantic_q).tolist()
            similarities=[.40*x+.60*max(0.,y) for x,y in zip(similarities,semantic_sim)]
        out=[]
        for idx in eligible:
            r=self.records[idx]
            raw=float(similarities[idx])
            if mode=='baseline':
                score=raw
                reasons=[f'증상 TF-IDF 유사도 {score:.3f}']
            else:
                items=[(.38,raw)]
                reasons=[f'텍스트/의미 벡터 유사도 {raw:.3f}']
                for label,a,b,w in [
                    ('설비',q.equipment,r.equipment,.13),('공정',q.process,r.process,.08),
                    ('Alarm',q.alarm,r.alarm,.12),('구성',q.configuration,r.configuration,.05),
                    ('제품군',q.product_grade,r.product_grade,.02)]:
                    same=compatible(a,b)
                    if same is not None:
                        items.append((w,float(same)))
                        reasons.append(f'{label} '+('일치' if same else '불일치'))
                tag=tag_similarity(q.context_tags,r.context_tags)
                if tag is not None:
                    items.append((.14,tag))
                    reasons.append(f'운전 Context 태그 유사도 {tag:.2f}')
                metric=metric_similarity(q.measurements,r.measurements)
                if metric is not None:
                    items.append((.08,metric))
                    reasons.append(f'동일 단위 측정값 유사도 {metric:.2f} (모의 값 비교)')
                # Free-text conditions still contribute to vector score, even without tags.
                score=sum(w*x for w,x in items)/sum(w for w,_ in items)
                if q.equipment and r.equipment and compatible(q.equipment,r.equipment) is False:
                    score *= .30;reasons.append('서로 다른 설비: 강한 감점')
                if q.alarm and r.alarm and compatible(q.alarm,r.alarm) is False:
                    score *= .62;reasons.append('서로 다른 Alarm: 감점')
                if tag==0:
                    score *= .53;reasons.append('Context 태그 충돌: 감점')
            if score>=(.055 if mode=='baseline' else .115):
                out.append(Hit(r,round(float(score),6),reasons))
        return sorted(out,key=lambda h:(-h.score,h.record.id))[:k]
