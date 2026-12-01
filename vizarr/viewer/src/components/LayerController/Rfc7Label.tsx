import { ContentCopy } from "@mui/icons-material";
import { Divider, IconButton, Link, Popover, Typography } from "@mui/material";
import React from "react";
import type { Rfc7Channel } from "../../utils";

// CURIE -> bioregistry resolver; full URIs link as-is
const curieUrl = (x: string) => (/^[a-z][a-z0-9+.-]*:\/\//i.test(x) ? x : `https://bioregistry.io/${x}`);

const describe = (c: Rfc7Channel) =>
  c.bio?.entities
    .map((e) => `${e.role}: ${e.name}${e.external_ids?.length ? ` (${e.external_ids.join(", ")})` : ""}`)
    .join(" · ") || c.name;

/**
 * Channel (or label) name; with RFC-7 metadata it gets a tooltip and opens a popover with the
 * channel identity (element name, id) and biochemical_metadata (CURIEs via bioregistry.io).
 */
export default function Rfc7Label({ label, channel }: { label: string; channel?: Rfc7Channel }) {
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
          {channel.bio && <Divider style={{ margin: "4px 0", borderColor: "#888" }} />}
          {channel.bio?.entities.map((e) => (
            <Typography key={`${e.role}-${e.name}`} variant="caption" component="div">
              <b>{e.role}</b>: {e.name}{" "}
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
          {channel.organism && (
            <Typography variant="caption" component="div">
              <b>organism</b>: {channel.organism.name}{" "}
              {channel.organism.external_ids?.map((x) => (
                <Link key={x} href={curieUrl(x)} target="_blank" rel="noopener noreferrer">
                  {x}{" "}
                </Link>
              ))}
            </Typography>
          )}
          {channel.acquisition && (
            <>
              <Divider style={{ margin: "4px 0", borderColor: "#888" }} />
              <Typography variant="caption" component="div">
                <b>Acquisition (fluorescence)</b>
              </Typography>
              {Object.entries(channel.acquisition).map(([k, v]) => (
                <Typography key={k} variant="caption" component="div">
                  {k.replaceAll("_", " ")}: {String(v)}
                </Typography>
              ))}
            </>
          )}
        </div>
      </Popover>
    </>
  );
}
