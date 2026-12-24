import okafufu_sdk as ok
from okafufu_sdk import OkafufuClient

with OkafufuClient(
    "ak_YOUR_KEY",
    base_url="http://localhost:5000/api/v1",
    upload_url="http://localhost:5002/upload",
) as client:
    try:
        print(client.test())

        up_user = client.upload_file("./tests/downunder.jpg")
        res = client.user_upsert(
            ok.proto.UserItem(
                username="downunder",
                display_name="Down Under",
                bio="Classifieds & sponsorships",
                location="Tallinn, Estonia",
                website="https://example.com",
                social_media={
                    "youtube": ok.proto.UserSocialInput(
                        url="@downunder", reachnum=12000
                    )
                },
                storage_token=up_user.storage_token,
            ),
            on_conflict="update",
        )
        user = res.items[0]
        print(user)

        up_post = client.upload_file("./tests/downunder.jpg")
        res = client.post_upsert(
            ok.proto.PostItem(
                username=user.username,
                aux_id="tallinn-center-billboard-1",
                kind="inventory",
                content="Billboard in Tallinn city center",
                media=ok.proto.PostMedia(image_ids=[up_post.file_id]),
                metadata={
                    "type": "ooh",
                    "location": {"label": "Tallinn, Estonia"},
                    "currency": "EUR",
                    "price_unit": "per_day",
                },
                price=150.0,
                storage_token=up_post.storage_token,
            ),
            on_conflict="update",
        )
        post = res.items[0]
        print(post)

        up_pl = client.upload_file("./tests/downunder.jpg")
        res = client.placement_upsert(
            ok.proto.PlacementItem(
                metadata={
                    "type": "ooh",
                    "where": {"name": "@downunder"},
                    "advertiser": {"name": "HelloFresh"},
                    "observation": {"first_seen_at": "2026-12-12"},
                    "posts": [
                        {"post_id": post.id, "role": "inventory"}
                    ],  # FIXME: Why its not post_id?
                },
                storage_token=up_pl.storage_token,
            ),
            on_conflict="update",
        )
        print(res)
    except ok.ErrorConflict as e:
        print(e.status, e.code, e.data)
    except ok.ErrorInvalid as e:
        print(e.status, e.code, e.msgs)
    except ok.ErrorAuth as e:
        print(e.status, e.code)
    except ok.ErrorRateLimit as e:
        print(e.status, e.code)
    except ok.ErrorConnection as e:
        print(e.path, e.msgs)
    except ok.Error as e:
        print(e.status, e.msgs, e.raw)
