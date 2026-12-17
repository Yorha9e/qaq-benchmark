# Recall Funnel Audit

- generated_at: `2026-12-04T12:51:21.543558+00:00`
- llm_calls: `0`
- corpus_chunks: `13856`

## GT document funnel

| mode | qid | GT docs | in fused pool | beta qualified | legacy qualified | in top-6 | archived | cited | top6 match |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| A | erb_project_related_0365 | 9 | 8 | 8 | 8 | 2 | 2 | 2 | True |
| A | erb_project_related_0367 | 9 | 7 | 7 | 7 | 3 | 3 | 3 | True |
| A | erb_project_related_0379 | 8 | 7 | 7 | 7 | 2 | 2 | 2 | True |
| A | erb_project_related_0353 | 2 | 1 | 1 | 1 | 1 | 1 | 1 | True |
| B | erb_project_related_0365 | 9 | 9 | 9 | 9 | 1 | 1 | 1 | True |
| B | erb_project_related_0367 | 9 | 8 | 8 | 8 | 3 | 3 | 3 | True |
| B | erb_project_related_0379 | 8 | 8 | 8 | 8 | 2 | 2 | 2 | True |
| B | erb_project_related_0353 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | True |

## GT document coverage by context budget

| mode | qid | k=6 | k=10 | k=12 | k=16 | k=20 | GT total |
|---|---|---:|---:|---:|---:|---:|---:|
| A | erb_project_related_0365 | 2 | 4 | 4 | 5 | 6 | 9 |
| A | erb_project_related_0367 | 3 | 5 | 5 | 6 | 7 | 9 |
| A | erb_project_related_0379 | 2 | 3 | 5 | 6 | 7 | 8 |
| A | erb_project_related_0353 | 1 | 1 | 1 | 1 | 1 | 2 |
| B | erb_project_related_0365 | 1 | 4 | 4 | 4 | 4 | 9 |
| B | erb_project_related_0367 | 3 | 4 | 5 | 7 | 8 | 9 |
| B | erb_project_related_0379 | 2 | 3 | 5 | 6 | 7 | 8 |
| B | erb_project_related_0353 | 2 | 2 | 2 | 2 | 2 | 2 |

## Per-GT detail

### A erb_project_related_0365

- `confluence/dsid_b01c12d7b75240c6a712313d764bd8a7.md`: pool=False beta=False legacy=False top6=False archived=False cited=False server_pos=[] matched_by=[]
- `google_drive/dsid_e5a26c404092453ab2ce88abc76d2ebf.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[11] matched_by=['bm25']
- `slack/dsid_db9c549c8c1740778e29b4351689b9c5.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[25] matched_by=['bm25']
- `confluence/dsid_4b145e62988d40bab07d2bc3e66206a0.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[6] matched_by=['bm25', 'dense']
- `google_drive/dsid_b78080193f474c3b99811541b7be74d3.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[18] matched_by=['bm25']
- `linear/dsid_4680a1c924c24f0b9369809e0038ea31.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[1] matched_by=['bm25', 'dense', 'title']
- `github/dsid_99c13a4a518442b1819aa5cf02a52f3f.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[3] matched_by=['bm25', 'dense']
- `github/dsid_105c8412280b4fe9abddec455c092216.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[21] matched_by=['bm25']
- `linear/dsid_9291e4abdec54e108c37f0c0918f5972.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[40] matched_by=['dense']

### A erb_project_related_0367

- `confluence/dsid_b632b2d6f86f41c6820e52ae56549a35.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[6, 31] matched_by=['dense', 'entity', 'title']
- `confluence/dsid_2dc6ac1e1db14588913165002c062961.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[9, 30] matched_by=['dense', 'title']
- `confluence/dsid_0b129c86cc6240b088a137d6634eef25.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[4, 5, 8, 16, 19, 38, 39] matched_by=['bm25', 'dense', 'entity', 'title']
- `confluence/dsid_85ade33e53334639be778b9c7aabe637.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[11, 14, 18] matched_by=['bm25', 'dense', 'title']
- `gmail/dsid_d11b935761d94f10911c358aba04f4df.md`: pool=False beta=False legacy=False top6=False archived=False cited=False server_pos=[] matched_by=[]
- `confluence/dsid_8d97d64cfcb14cd3b13589b86b0a0c02.md`: pool=False beta=False legacy=False top6=False archived=False cited=False server_pos=[] matched_by=[]
- `jira/dsid_51895b7e9f2942898291b66b72886b15.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[1] matched_by=['bm25', 'dense', 'entity']
- `slack/dsid_b64f6bb160574675932dacbbfaa59965.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[7] matched_by=['bm25', 'dense']
- `gmail/dsid_d8f3577836ad4646a404dc043115156d.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[3] matched_by=['bm25', 'dense', 'entity']

### A erb_project_related_0379

- `confluence/dsid_5094ef74d2e249919de1aa6db7c5d0e7.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[25] matched_by=['title']
- `jira/dsid_cd46e89bb40a4dd7b243aabf43c98086.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[1] matched_by=['bm25', 'dense', 'title']
- `confluence/dsid_7f6bde5cefa543a7b1943ffaf5a8a9f1.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[22, 24] matched_by=['dense']
- `confluence/dsid_acd1d77ed9044f3691d06a9ccc6bf417.md`: pool=False beta=False legacy=False top6=False archived=False cited=False server_pos=[] matched_by=[]
- `confluence/dsid_c5848fca4e1c4cc48164aa3e53e5741b.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[37] matched_by=['dense']
- `confluence/dsid_d64cf51ff0db444c92d57cf1a5981b75.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[33] matched_by=['dense']
- `linear/dsid_a2d5f7ee89c14d4ab02e82aa94f22c18.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[4] matched_by=['bm25', 'dense']
- `confluence/dsid_57a712a7419d4e84bccfcf08c8c010a5.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[3, 16, 31] matched_by=['bm25', 'dense']

### A erb_project_related_0353

- `confluence/dsid_a3f94972391244f38ef773c05926af83.md`: pool=False beta=False legacy=False top6=False archived=False cited=False server_pos=[] matched_by=[]
- `confluence/dsid_58bdb9f3bb4241e089f4f2b102765db4.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[2, 4, 17, 24] matched_by=['bm25', 'dense', 'entity', 'title']

### B erb_project_related_0365

- `confluence/dsid_b01c12d7b75240c6a712313d764bd8a7.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[23, 25, 35] matched_by=['bm25', 'title']
- `google_drive/dsid_e5a26c404092453ab2ce88abc76d2ebf.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[81] matched_by=['bm25', 'dense']
- `slack/dsid_db9c549c8c1740778e29b4351689b9c5.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[168] matched_by=['bm25']
- `confluence/dsid_4b145e62988d40bab07d2bc3e66206a0.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[2] matched_by=['bm25', 'dense']
- `google_drive/dsid_b78080193f474c3b99811541b7be74d3.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[97] matched_by=['bm25']
- `linear/dsid_4680a1c924c24f0b9369809e0038ea31.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[118] matched_by=['bm25', 'dense', 'title']
- `github/dsid_99c13a4a518442b1819aa5cf02a52f3f.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[41] matched_by=['bm25', 'dense', 'entity', 'title']
- `github/dsid_105c8412280b4fe9abddec455c092216.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[46] matched_by=['bm25', 'entity']
- `linear/dsid_9291e4abdec54e108c37f0c0918f5972.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[123, 129, 144, 148, 150] matched_by=['bm25', 'dense', 'title']

### B erb_project_related_0367

- `confluence/dsid_b632b2d6f86f41c6820e52ae56549a35.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[2, 20, 21, 40] matched_by=['bm25', 'dense', 'entity', 'title']
- `confluence/dsid_2dc6ac1e1db14588913165002c062961.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[7, 27] matched_by=['dense', 'title']
- `confluence/dsid_0b129c86cc6240b088a137d6634eef25.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[1, 3, 4, 8, 14, 16, 19, 38] matched_by=['bm25', 'dense', 'entity', 'title']
- `confluence/dsid_85ade33e53334639be778b9c7aabe637.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[6, 12, 17] matched_by=['bm25', 'dense', 'title']
- `gmail/dsid_d11b935761d94f10911c358aba04f4df.md`: pool=False beta=False legacy=False top6=False archived=False cited=False server_pos=[] matched_by=[]
- `confluence/dsid_8d97d64cfcb14cd3b13589b86b0a0c02.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[10, 39] matched_by=['bm25', 'dense', 'entity']
- `jira/dsid_51895b7e9f2942898291b66b72886b15.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[80] matched_by=['bm25', 'dense', 'entity']
- `slack/dsid_b64f6bb160574675932dacbbfaa59965.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[119] matched_by=['bm25', 'dense', 'entity']
- `gmail/dsid_d8f3577836ad4646a404dc043115156d.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[41] matched_by=['bm25', 'dense', 'entity']

### B erb_project_related_0379

- `confluence/dsid_5094ef74d2e249919de1aa6db7c5d0e7.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[14, 35] matched_by=['bm25', 'title']
- `jira/dsid_cd46e89bb40a4dd7b243aabf43c98086.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[41] matched_by=['bm25', 'dense', 'title']
- `confluence/dsid_7f6bde5cefa543a7b1943ffaf5a8a9f1.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[2, 21, 39] matched_by=['bm25', 'dense']
- `confluence/dsid_acd1d77ed9044f3691d06a9ccc6bf417.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[6, 32, 37] matched_by=['bm25', 'dense', 'title']
- `confluence/dsid_c5848fca4e1c4cc48164aa3e53e5741b.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[31] matched_by=['dense']
- `confluence/dsid_d64cf51ff0db444c92d57cf1a5981b75.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[28, 38] matched_by=['dense']
- `linear/dsid_a2d5f7ee89c14d4ab02e82aa94f22c18.md`: pool=True beta=True legacy=True top6=False archived=False cited=False server_pos=[80] matched_by=['bm25', 'dense']
- `confluence/dsid_57a712a7419d4e84bccfcf08c8c010a5.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[1, 4, 5, 17, 40] matched_by=['bm25', 'dense']

### B erb_project_related_0353

- `confluence/dsid_a3f94972391244f38ef773c05926af83.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[16, 18] matched_by=['bm25', 'dense']
- `confluence/dsid_58bdb9f3bb4241e089f4f2b102765db4.md`: pool=True beta=True legacy=True top6=True archived=True cited=True server_pos=[1, 2, 3, 5, 7, 13, 20, 27, 38] matched_by=['bm25', 'dense', 'entity', 'title']
