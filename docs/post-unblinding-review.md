# Post-unblinding review and large recovery archives

The local review interface supports a separate evidence reconciliation workspace
after a candidate is sealed and references are explicitly unblinded. It makes no
model calls or external searches.

## Reconcile historical evidence

In **Sources and manuscript**, open **Blinded trial: plan, freeze and compare**.
After unblinding, choose **Create separate reconciliation and revision workspace**.
Supply a new folder outside the sealed trial, a reviewer and a reason. Open the
new workspace from the project chooser.

The new workspace contains a separate `revision-draft.docx`, the original open
queries, admitted source records and indexed unblinded references. It preserves
the sealed candidate and its ZIP. It is an evidence-review starting point, with
an explicitly non-blinded revision draft. It does not automatically transfer
analysis approvals, accept tracked changes or assemble a new submission pack.

For each historical answer, select a query and an exact source passage. Record
the finding and what still needs current confirmation. Categories also cover
abstract, methods, declarations, references and other completeness differences.
The evidence view shows the quotation and location beside the historical finding
and current author decision. Recording evidence never closes an author query.
Use **Author questions** for a separate current decision and any required proofs.
Changed source bytes or query wording make the historical mapping stale.

## Match figure versions

Under **Figures**, record a candidate figure, indexed reference image location,
reference figure number and panel correspondence. Relationships cover identical
panel sets, renumbering, rearrangement, reduced or expanded composites and
alternative versions. State additions and omissions explicitly. The record is a
human correspondence assessment, with no inferred clinical or reproduction
approval. A changed legend, displayed image or reference invalidates it.

Caption marker checks recognise colours, dashed/dotted/solid modifiers and
generic shape words. An unspecified colour or style remains unknown; conflicting
explicit colours or styles still warn. These are text clues only, not image
recognition or verification that every annotation is present.

## Review recompressed PDF figures

Exact Word and PDF image checks remain available. Where Office recompression
prevents exact PDF identity matching, use **Record visual PDF figure checks**.
Compare the original display image, Word placement and the rendered PDF page.
Record the page, reviewer and checks performed. The PDF page must contain an
image. The application cannot establish that the reviewer actually inspected it.

The record binds the Word file, PDF, displayed image and complete figure record.
A current visual record resolves the missing PDF counterpart review item and is
reported separately under `manually_reviewed`, with `exact_identity: false`.
It cannot waive a failed explicit exact placement or a clinical approval.
Changed files reopen the check. Restore relocations can require fresh reviews.

## Encrypted recovery format

New `.porx` exports use format 2: the literal header
`PAPER-RECOVERY-ENC-2\n`, a random 16-byte salt, random 12-byte nonce,
AES-256-GCM ciphertext and a 16-byte authentication tag. The complete header,
salt and nonce are authenticated as additional data. Argon2id derives the key
with three iterations, four lanes and 64 MiB of memory. New exports use fresh
salt and nonce. Legacy format 1 Fernet/Argon2id archives remain readable.

ZIP creation, encryption, authentication, hashing and extraction stream through
bounded buffers. The existing 2 GiB uncompressed project budget still applies;
the encrypted payload limit includes additional ZIP/manifest overhead. The
whole archive must authenticate before ZIP inspection or a restored project can
be exposed. Restore uses a fresh folder and preserves existing projects.

Use protected source, operating-system temporary and restore storage. Temporary
plaintext exists during export and decryption and is closed automatically;
this is not a secure-erasure guarantee. Store a unique passphrase separately.
No password is placed in project records or accepted as a CLI argument. A lost
passphrase cannot be recovered. Existing unencrypted archives are not replaced
automatically.

## Offline regression checks

Synthetic tests cover early-unblinding rejection, unchanged sealed evidence,
historical answers leaving questions open, stale citations, figure changes,
PDF review expiry, marker contradictions, exports above the old 127 MiB limit,
legacy restores, wrong passwords, truncated/modified/appended ciphertext and
existing restore destinations. The private manuscript replay stays outside this
public repository. Keep live model tests disabled.
