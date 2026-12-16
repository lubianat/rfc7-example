import { ContentCopy } from "@mui/icons-material";
import { Divider, IconButton, Link, Popover, Typography } from "@mui/material";
import React from "react";
import type { Rfc7Channel } from "../../utils";

// CURIE -> bioregistry resolver; full URIs link as-is
const curieUrl = (x: string) => (/^[a-z][a-z0-9+.-]*:\/\//i.test(x) ? x : `https://bioregistry.io/${x}`);

const describe = (c: Rfc7Channel) =>
  c.bio?.entities
    .map((e) => `${e.role ?? "entity"}: ${e.name}${e.external_ids?.length ? ` (${e.external_ids.join(", ")})` : ""}`)
    .join(" · ") || c.name;

/**
 * Channel (or label) name; with RFC-7 metadata it gets a tooltip and opens a popover with the
 * channel identity (element name, id) and biochemical_metadata (CURIEs via bioregistry.io).
 */
export default function Rfc7Label({
  label,
  channel,
  extra,
}: { label: string; channel?: Rfc7Channel; extra?: React.ReactNode }) {
  const [anchorEl, setAnchorEl] = React.useState<HTMLElement | null>(null);
  if (!channel) {
    return (
      <Typography variant="caption" noWrap>
        {label}
      </Typography>
    );
  }
  return (
    <>
      <Typography
        variant="caption"
        noWrap
        title={describe(channel)}
        onClick={(e) => setAnchorEl(e.currentTarget)}
        style={{ cursor: "pointer", textDecoration: "underline dotted" }}
      >
        {label}
      </Typography>
      <Popover
        open={Boolean(anchorEl)}
        anchorEl={anchorEl}
        onClose={() => setAnchorEl(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "left" }}
        slotProps={{ paper: { sx: { bgcolor: "#000", backgroundImage: "none", border: "1px solid #888" } } }}
      >
        <div style={{ padding: 8, maxWidth: 340 }}>
          <Typography variant="caption" component="div">
            <b>{channel.name ?? label}</b>
          </Typography>
          {channel.id && (
            <Typography variant="caption" component="div" style={{ fontFamily: "monospace", fontSize: "0.65em" }}>
              {channel.id}
              <IconButton
                size="small"
                title="Copy id"
                onClick={() => navigator.clipboard?.writeText(channel.id)}
                style={{ padding: 2 }}
              >
                <ContentCopy style={{ fontSize: 12 }} />
              </IconButton>
            </Typography>
          )}
          {extra}
          {channel.bio && <Divider style={{ margin: "4px 0", borderColor: "#888" }} />}
          {(channel.bio?.signal_type || channel.bio?.labeling) && (
            <Typography variant="caption" component="div">
              {[channel.bio.signal_type, channel.bio.labeling?.join(", ")].filter(Boolean).join(" · ")}
            </Typography>
          )}
          {channel.bio?.entities.map((e) => (
            <Typography key={`${e.role}-${e.name}`} variant="caption" component="div">
              <b>{e.role ?? "entity"}</b>: {e.name}{" "}
              {e.external_ids?.map((x) => (
                <React.Fragment key={x}>
                  <Link href={curieUrl(x)} target="_blank" rel="noopener noreferrer">
                    {x}
                  </Link>{" "}
                </React.Fragment>
              ))}
            </Typography>
          ))}
          {channel.bio?.relationships?.map((r) => (
            <Typography key={`${r.subject}-${r.relation}-${r.object}`} variant="caption" component="div">
              {r.subject} <i>{r.relation}</i> {r.object}
            </Typography>
          ))}
          {channel.bio?.description && (
            <Typography variant="caption" component="div" style={{ opacity: 0.7, marginTop: 4 }}>
              {channel.bio.description}
            </Typography>
          )}
        </div>
      </Popover>
    </>
  );
}
