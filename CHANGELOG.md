# Changelog

## [0.8.1](https://github.com/bedrock-python/alembic-gauntlet/compare/alembic-gauntlet-v0.8.0...alembic-gauntlet-v0.8.1) (2026-12-30)


### Bug Fixes

* an env.py with its own version_table no longer fails four tests ([#89](https://github.com/bedrock-python/alembic-gauntlet/issues/89)) ([af7df8c](https://github.com/bedrock-python/alembic-gauntlet/commit/af7df8cd484483761acd5416a2b06937925d703a))
* the CHECK constraint test finds tables that name their own schema ([#90](https://github.com/bedrock-python/alembic-gauntlet/issues/90)) ([5f1f1e1](https://github.com/bedrock-python/alembic-gauntlet/commit/5f1f1e18926ec8962a79380db2df596aca15a5ed))

## [0.8.0](https://github.com/bedrock-python/alembic-gauntlet/compare/alembic-gauntlet-v0.7.0...alembic-gauntlet-v0.8.0) (2026-12-30)


### Features

* run the tests on a sync driver such as psycopg2 ([#87](https://github.com/bedrock-python/alembic-gauntlet/issues/87)) ([c3be774](https://github.com/bedrock-python/alembic-gauntlet/commit/c3be77487f80992383df614a43f52370e9df543e))

## [0.7.0](https://github.com/bedrock-python/alembic-gauntlet/compare/alembic-gauntlet-v0.6.0...alembic-gauntlet-v0.7.0) (2026-12-29)


### Features

* support Python 3.15 ([#84](https://github.com/bedrock-python/alembic-gauntlet/issues/84)) ([fc7c1cc](https://github.com/bedrock-python/alembic-gauntlet/commit/fc7c1cc198dd2ec14c8bd2eb326a2b166d847d47))

## [0.6.0](https://github.com/bedrock-python/alembic-gauntlet/compare/alembic-gauntlet-v0.5.0...alembic-gauntlet-v0.6.0) (2026-12-24)


### Features

* compare drift with the options of env.py ([#83](https://github.com/bedrock-python/alembic-gauntlet/issues/83)) ([318e4a1](https://github.com/bedrock-python/alembic-gauntlet/commit/318e4a175fa6ec66aec8cb30013881773aa33458))
* give each migration test its own database ([#80](https://github.com/bedrock-python/alembic-gauntlet/issues/80)) ([be505ea](https://github.com/bedrock-python/alembic-gauntlet/commit/be505ead21701646e6b180df127c3c8ba4d58d54))
* start the stairway from a given revision ([#82](https://github.com/bedrock-python/alembic-gauntlet/issues/82)) ([0983952](https://github.com/bedrock-python/alembic-gauntlet/commit/09839523e00f94cc2dc2539fa710487fbacf974d))

## [0.5.0](https://github.com/bedrock-python/alembic-gauntlet/compare/alembic-gauntlet-v0.4.0...alembic-gauntlet-v0.5.0) (2026-12-17)


### Features

* extra schemas on the migration search_path ([#77](https://github.com/bedrock-python/alembic-gauntlet/issues/77)) ([7fd7016](https://github.com/bedrock-python/alembic-gauntlet/commit/7fd7016171a738287e74ad355950e781349b2bc7))


### Bug Fixes

* step along the revision graph in the stairway and full downgrade ([#76](https://github.com/bedrock-python/alembic-gauntlet/issues/76)) ([b3147b4](https://github.com/bedrock-python/alembic-gauntlet/commit/b3147b434debfde57613ecb9e075fcc94213bbe1))

## [0.4.0](https://github.com/bedrock-python/alembic-gauntlet/compare/alembic-gauntlet-v0.3.1...alembic-gauntlet-v0.4.0) (2026-12-13)


### Features

* let Alembic own the transactions in migration tests ([#73](https://github.com/bedrock-python/alembic-gauntlet/issues/73)) ([f7a1a11](https://github.com/bedrock-python/alembic-gauntlet/commit/f7a1a114a3097c1a4f5af1ccfc655961b7a2df6d)), closes [#72](https://github.com/bedrock-python/alembic-gauntlet/issues/72)

## [0.3.1](https://github.com/bedrock-python/alembic-gauntlet/compare/alembic-gauntlet-v0.3.0...alembic-gauntlet-v0.3.1) (2026-10-16)


### Bug Fixes

* let a naming_convention template set both prefix and suffix rules of its category ([#56](https://github.com/bedrock-python/alembic-gauntlet/issues/56)) ([578bb90](https://github.com/bedrock-python/alembic-gauntlet/commit/578bb90568f65e902e304676a5ebf85ad227b88c)), closes [#54](https://github.com/bedrock-python/alembic-gauntlet/issues/54)
* make the stairway test upgrade the newest migration again after its downgrade ([#55](https://github.com/bedrock-python/alembic-gauntlet/issues/55)) ([27e3acb](https://github.com/bedrock-python/alembic-gauntlet/commit/27e3acbc5949fe2cdb12f58b7f05cd6dd3d53022)), closes [#53](https://github.com/bedrock-python/alembic-gauntlet/issues/53)

## [0.3.0](https://github.com/bedrock-python/alembic-gauntlet/compare/alembic-gauntlet-v0.2.2...alembic-gauntlet-v0.3.0) (2026-09-07)


### Features

* catch server-default, CHECK-constraint and enum drift the diff test misses ([#38](https://github.com/bedrock-python/alembic-gauntlet/issues/38)) ([92933a2](https://github.com/bedrock-python/alembic-gauntlet/commit/92933a228368de1b5476ea41d89d3c57c4767388))

## [0.2.2](https://github.com/bedrock-python/alembic-gauntlet/compare/alembic-gauntlet-v0.2.1...alembic-gauntlet-v0.2.2) (2026-09-06)


### Bug Fixes

* import PostgresContainer from testcontainers.community when it exists ([#35](https://github.com/bedrock-python/alembic-gauntlet/issues/35)) ([95bb17e](https://github.com/bedrock-python/alembic-gauntlet/commit/95bb17ee9a206c7e55db792a2631654d0de02927))


### Miscellaneous Chores

* release the asyncio extra the docs already describe ([#32](https://github.com/bedrock-python/alembic-gauntlet/issues/32)) ([14e418f](https://github.com/bedrock-python/alembic-gauntlet/commit/14e418fa1323a7090c0c6a48bb4c525ffd99acc3))

## [0.2.1](https://github.com/bedrock-python/alembic-gauntlet/compare/alembic-gauntlet-v0.2.0...alembic-gauntlet-v0.2.1) (2026-05-18)


### Bug Fixes

* add search pattern for __version__.py in release-please config ([#16](https://github.com/bedrock-python/alembic-gauntlet/issues/16)) ([adc75eb](https://github.com/bedrock-python/alembic-gauntlet/commit/adc75ebec944dc93e77b5f35c16a291ff1b3a6ab))
* **naming:** add uq prefixes/suffixes to allowed_index_* when uq convention is defined ([#18](https://github.com/bedrock-python/alembic-gauntlet/issues/18)) ([633e680](https://github.com/bedrock-python/alembic-gauntlet/commit/633e680457365e713a0ee018ca711cdccc8fd6db))

## [0.2.0](https://github.com/bedrock-python/alembic-gauntlet/compare/alembic-gauntlet-v0.1.0...alembic-gauntlet-v0.2.0) (2026-05-16)


### Features

* add allowed_fk_prefixes support to MigrationNamingMixin ([#3](https://github.com/bedrock-python/alembic-gauntlet/issues/3)) ([a69abe8](https://github.com/bedrock-python/alembic-gauntlet/commit/a69abe82e77c11a7e5ed2abab4dcacdd848036c1)), closes [#2](https://github.com/bedrock-python/alembic-gauntlet/issues/2)
* add naming validation for CHECK, UNIQUE, and PK constraints ([#6](https://github.com/bedrock-python/alembic-gauntlet/issues/6)) ([2bf30a7](https://github.com/bedrock-python/alembic-gauntlet/commit/2bf30a73d2f6a3d6880a14b73204e51518275641)), closes [#4](https://github.com/bedrock-python/alembic-gauntlet/issues/4)
* auto-derive naming rules from MetaData.naming_convention ([#7](https://github.com/bedrock-python/alembic-gauntlet/issues/7)) ([b673665](https://github.com/bedrock-python/alembic-gauntlet/commit/b6736651506b2929ff78093d8a18a82ad36d7d2d))


### Documentation

* add env.py guide and update naming convention docs ([#9](https://github.com/bedrock-python/alembic-gauntlet/issues/9)) ([84f5c6f](https://github.com/bedrock-python/alembic-gauntlet/commit/84f5c6f11fbd2f31ca50de1141f6970d7bbbb1c6))

## 0.1.0 (2026-05-09)


### Features

* initial release of alembic-gauntlet ([26d494c](https://github.com/bedrock-python/alembic-gauntlet/commit/26d494c0cdb6ffade0faa49a85e97bfdee12cd99))

## Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
