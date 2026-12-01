"""服务商随附的 models delta 必须做 snake_case → camelCase 翻译。

这条曾是真实事故：`context_window`/`max_tokens` 只在单条模型接口翻译过，
随服务商一起提交的 patches 没走同一套映射，保存后上下文与最大输出被静默丢掉。
"""

from app.api.admin.ai_configs import CatalogModelDelta


def test_delta_translates_model_metadata_to_catalog_case():
    delta = CatalogModelDelta(
        added=["m-new"],
        removed=["m-old"],
        patches=[
            {
                "id": "m-1",
                "data": {
                    "name": "DeepSeek Chat",
                    "input": ["text"],
                    "context_window": 128000,
                    "max_tokens": 8192,
                    "reasoning_effort": "high",
                    "reasoning": True,
                },
            }
        ],
    )

    body = delta.to_catalog_body()
    assert body["patches"][0]["data"] == {
        "name": "DeepSeek Chat",
        "input": ["text"],
        "contextWindow": 128000,
        "maxTokens": 8192,
        "reasoningEffort": "high",
        "reasoning": True,
    }


def test_delta_drops_unset_fields_so_auto_is_the_only_way_to_clear_effort():
    delta = CatalogModelDelta(patches=[{"id": "m-1", "data": {"name": "x"}}])
    assert delta.to_catalog_body()["patches"][0]["data"] == {"name": "x"}


def test_catalog_ref_in_use_ignores_unpublished_rows_and_cleans_them_up():
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from app.api.admin.ai_configs import _catalog_ref_in_use, _cleanup_inactive_configs
    from app.core.database import Base
    from app.models.ai_config import AiModelConfig

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[AiModelConfig.__table__])
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        db.add_all(
            [
                AiModelConfig(id=1, name="默认模型", model_ref="p/default", is_active=True, is_chat_selectable=True),
                AiModelConfig(id=2, name="上架模型", model_ref="p/visible", is_active=False, is_chat_selectable=True),
                AiModelConfig(id=3, name="已下架模型", model_ref="p/offline", is_active=False, is_chat_selectable=False),
            ]
        )
        db.commit()

        assert _catalog_ref_in_use(db, "p/default") is not None
        assert _catalog_ref_in_use(db, "p/visible") is not None
        assert _catalog_ref_in_use(db, "p/offline") is None

        _cleanup_inactive_configs(db, ["p/default", "p/visible", "p/offline"])
        remaining = {row.model_ref for row in db.scalars(select(AiModelConfig))}
        assert remaining == {"p/default", "p/visible"}
    finally:
        db.close()
        engine.dispose()
