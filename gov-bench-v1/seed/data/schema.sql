-- Schema-only dump from golang-im SQLite (no row data).
-- Generated for gov-bench-v1; source DB opened read-only.

-- table: conversations (table=conversations)
CREATE TABLE `conversations` (`cov_id` varchar(128),`chat_type` varchar(16) NOT NULL,`current_watermark` integer NOT NULL DEFAULT 0,`last_msg_id` integer DEFAULT 0,`last_msg_time` integer NOT NULL DEFAULT 0,`last_msg_preview` varchar(128) DEFAULT "",`created_at` datetime NOT NULL,`updated_at` datetime NOT NULL,PRIMARY KEY (`cov_id`));

-- table: friendships (table=friendships)
CREATE TABLE `friendships` (`id` integer PRIMARY KEY AUTOINCREMENT,`user_id` varchar(36) NOT NULL,`friend_id` varchar(36) NOT NULL,`initiator_id` varchar(36) NOT NULL,`status` varchar(16) NOT NULL DEFAULT "pending",`remark` varchar(64) DEFAULT "",`created_at` datetime NOT NULL,`updated_at` datetime NOT NULL,`deleted_at` datetime);

-- table: group_members (table=group_members)
CREATE TABLE `group_members` (`id` integer PRIMARY KEY AUTOINCREMENT,`group_id` varchar(36) NOT NULL,`user_id` varchar(36) NOT NULL,`role` varchar(16) NOT NULL DEFAULT "member",`muted` numeric NOT NULL DEFAULT false,`muted_by` varchar(36) DEFAULT "",`muted_at` integer DEFAULT 0,`joined_via` varchar(16) NOT NULL DEFAULT "invite",`created_at` datetime,`updated_at` datetime,`deleted_at` datetime);

-- table: groups (table=groups)
CREATE TABLE `groups` (`id` varchar(36),`name` varchar(64) NOT NULL,`avatar_url` varchar(255) DEFAULT "",`announcement` varchar(512) DEFAULT "",`owner_id` varchar(36) NOT NULL,`max_members` integer NOT NULL DEFAULT 500,`status` tinyint NOT NULL DEFAULT 1,`created_at` datetime,`updated_at` datetime,`deleted_at` datetime,PRIMARY KEY (`id`));

-- table: media_assets (table=media_assets)
CREATE TABLE `media_assets` (`m_id` varchar(64),`uploader_id` varchar(36) NOT NULL,`access_level` varchar(16) NOT NULL DEFAULT "private",`media_type` varchar(16) NOT NULL,`file_size` integer NOT NULL,`file_ext` varchar(16) NOT NULL,`file_sha256` varchar(64) NOT NULL,`storage_path` varchar(255) NOT NULL,`access_url` varchar(255) NOT NULL,`duration` integer DEFAULT 0,`width` integer DEFAULT 0,`height` integer DEFAULT 0,`created_at` datetime NOT NULL,PRIMARY KEY (`m_id`));

-- table: messages (table=messages)
CREATE TABLE `messages` (`id` integer PRIMARY KEY AUTOINCREMENT,`cov_id` varchar(128) NOT NULL,`seq` integer NOT NULL,`stanza_id` varchar(64) NOT NULL,`chat_type` varchar(16) NOT NULL DEFAULT "chat",`from_uid` varchar(36) NOT NULL,`to_uid` varchar(36) NOT NULL,`content_type` tinyint NOT NULL DEFAULT 1,`content` text NOT NULL,`media_id` varchar(64) DEFAULT "",`extra` text DEFAULT "",`status` tinyint NOT NULL DEFAULT 1,`timestamp` integer NOT NULL,`created_at` datetime NOT NULL);

-- table: user_posts (table=user_posts)
CREATE TABLE `user_posts` (`id` integer PRIMARY KEY AUTOINCREMENT,`user_id` varchar(36) NOT NULL,`media_type` varchar(16) NOT NULL,`content` text,`media_url` varchar(512) DEFAULT "",`bilibili_bv_id` varchar(32) DEFAULT "",`bilibili_meta` text DEFAULT "",`created_at` datetime NOT NULL,`deleted_at` datetime, `link_preview_json` text DEFAULT "");

-- table: user_sessions (table=user_sessions)
CREATE TABLE `user_sessions` (`id` varchar(36),`user_id` varchar(36) NOT NULL,`device_class` varchar(16) NOT NULL,`device_name` varchar(64) DEFAULT "",`refresh_token_hash` varchar(128) NOT NULL,`token_version` integer NOT NULL DEFAULT 1,`ip_address` varchar(45) DEFAULT "",`is_revoked` tinyint NOT NULL DEFAULT 0,`expires_at` datetime NOT NULL,`last_active_at` datetime NOT NULL,`created_at` datetime NOT NULL,PRIMARY KEY (`id`));

-- table: users (table=users)
CREATE TABLE `users` (`id` varchar(36),`username` varchar(64) NOT NULL,`password_hash` varchar(128) NOT NULL,`avatar_url` varchar(255) DEFAULT "",`signature` varchar(255) DEFAULT "",`role` varchar(16) NOT NULL DEFAULT "user",`status` tinyint NOT NULL DEFAULT 1,`token_version` integer NOT NULL DEFAULT 1,`created_at` datetime,`updated_at` datetime,`deleted_at` datetime, `nickname` varchar(64) DEFAULT "",PRIMARY KEY (`id`));

-- index: idx_friendship_user_status (table=friendships)
CREATE INDEX `idx_friendship_user_status` ON `friendships`(`status`) WHERE deleted_at IS NULL;

-- index: idx_friendships_deleted_at (table=friendships)
CREATE INDEX `idx_friendships_deleted_at` ON `friendships`(`deleted_at`);

-- index: idx_group_member_user (table=group_members)
CREATE INDEX `idx_group_member_user` ON `group_members`(`user_id`);

-- index: idx_group_members_deleted_at (table=group_members)
CREATE INDEX `idx_group_members_deleted_at` ON `group_members`(`deleted_at`);

-- index: idx_groups_deleted_at (table=groups)
CREATE INDEX `idx_groups_deleted_at` ON `groups`(`deleted_at`);

-- index: idx_groups_owner_id (table=groups)
CREATE INDEX `idx_groups_owner_id` ON `groups`(`owner_id`);

-- index: idx_media_sha256 (table=media_assets)
CREATE INDEX `idx_media_sha256` ON `media_assets`(`file_sha256`);

-- index: idx_media_uploader (table=media_assets)
CREATE INDEX `idx_media_uploader` ON `media_assets`(`uploader_id`,`created_at`);

-- index: idx_messages_cov_seq (table=messages)
CREATE INDEX `idx_messages_cov_seq` ON `messages`(`cov_id`,`seq`);

-- index: idx_messages_stanza (table=messages)
CREATE INDEX `idx_messages_stanza` ON `messages`(`stanza_id`);

-- index: idx_messages_time (table=messages)
CREATE INDEX `idx_messages_time` ON `messages`(`timestamp`);

-- index: idx_posts_user (table=user_posts)
CREATE INDEX `idx_posts_user` ON `user_posts`(`user_id`,`created_at`);

-- index: idx_sessions_user_class (table=user_sessions)
CREATE INDEX idx_sessions_user_class ON user_sessions(user_id, device_class, is_revoked);

-- index: idx_user_posts_deleted_at (table=user_posts)
CREATE INDEX `idx_user_posts_deleted_at` ON `user_posts`(`deleted_at`);

-- index: idx_user_sessions_user_id (table=user_sessions)
CREATE INDEX `idx_user_sessions_user_id` ON `user_sessions`(`user_id`);

-- index: idx_users_deleted_at (table=users)
CREATE INDEX `idx_users_deleted_at` ON `users`(`deleted_at`);

-- index: idx_users_role (table=users)
CREATE INDEX `idx_users_role` ON `users`(`role`);

-- index: idx_users_status (table=users)
CREATE INDEX `idx_users_status` ON `users`(`status`);

-- index: uq_active_friendship (table=friendships)
CREATE UNIQUE INDEX `uq_active_friendship` ON `friendships`(`user_id`,`friend_id`) WHERE deleted_at IS NULL;

-- index: uq_active_group_member (table=group_members)
CREATE UNIQUE INDEX `uq_active_group_member` ON `group_members`(`group_id`,`user_id`) WHERE deleted_at IS NULL;

-- index: uq_cov_seq (table=messages)
CREATE UNIQUE INDEX `uq_cov_seq` ON `messages`(`cov_id`,`seq`);

-- index: uq_cov_stanza (table=messages)
CREATE UNIQUE INDEX uq_cov_stanza ON messages(cov_id, stanza_id) WHERE stanza_id != '' AND stanza_id IS NOT NULL;

-- index: uq_users_username (table=users)
CREATE UNIQUE INDEX `uq_users_username` ON `users`(`username`) WHERE deleted_at IS NULL;

