import itertools
import okafufu_sdk as ok
from okafufu_sdk import OkafufuClient

with OkafufuClient(
    "ak_YOUR_KEY",
    base_url="http://localhost:5000/api/v1",
) as client:
    # 1. Recent placements (newest first, auto-paginates across pages)
    print("--- Recent placements ---")
    pl_page = client.placement_search(ok.proto.PlacementSearchIn(limit=5))
    for pl in itertools.islice(pl_page.iter_items(), 10):
        obs = pl.metadata.get("observation")
        first_seen = obs.get("first_seen_at") if isinstance(obs, dict) else None
        print(pl.placement_id, pl.where_username, pl.advertiser, first_seen, pl.post_ids)
        print(pl)

    # 2. Recent posts with owner attached
    print("--- Recent posts ---")
    post_page = client.post_search(
        ok.proto.PostSearchIn(include=["owner"], limit=5)
    )
    for post in post_page.items:
        reach = post.owner.reachnum if post.owner else None
        currency = post.metadata.get("currency")
        print(post.post_id, post.username, post.kind, post.price, currency, reach)
        print(post)

    # 3. Page through recent users (2 pages of 5)
    print("--- Recent users ---")
    user_page = client.user_search(ok.proto.UserSearchIn(limit=5))
    for page_no, batch in enumerate(user_page.iter_pages(), start=1):
        print(f"page {page_no}: {len(batch.items)} users (has_more={batch.has_more})")
        for user in batch.items:
            print(user)
            print(f"  {user.user_id} v{user.version} @{user.username}")
        if page_no >= 2:
            break
