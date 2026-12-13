# FicusPulse in pictures

[Project home](../../README.md) · [Run the demo](../../README.md#try-the-demo) · [Refresh the screenshots](../../CONTRIBUTING.md#screenshots)

These screenshots show a fictional store with six monitors and three check locations. All times are in UTC. Select any image to open it at full resolution.

## Overview

All six monitors are currently up. The red segments on the 24-hour timeline show two earlier outages. Coverage reports how much of the selected period had a known result.

[![Overview with uptime, coverage, response time and incident charts](overview.png)](overview.png)

## A week of performance

The hourly heatmap and the mobile LCP ranking share a dashboard with regional check results. The slowest product is visible even when the median response time is stable.

[![Seven-day custom dashboard with heatmap and mobile LCP ranking](dashboard.png)](dashboard.png)

## A single product page

Choose `/products/42` inside the `/products/:id` group. The chart compares mobile and desktop visitors. The table keeps the group totals and individual products in view.

<p align="center">
  <a href="visitors.png"><img src="visitors.png" width="510" alt="Mobile and desktop LCP, INP and CLS for the product group and three pages"></a>
</p>

## Checkout

The gap in the response time chart lines up with a failed interval. The recent checks table breaks down each request by location and network phase.

[![Checkout monitor with latency, downtime and network timings](monitor.png)](monitor.png)

## Regional agents

The primary server runs checks locally. This example adds two agents in Virginia and Singapore.

[![World map and agent check-in times](agents.png)](agents.png)

## Incident history

Expand an incident to see which check failed, when the incident opened and when enough successful checks confirmed recovery.

[![Search and checkout outages with confirmed recovery times](incidents.png)](incidents.png)

## Mobile overview

The same overview at a viewport width of 390 pixels.

<p align="center">
  <a href="mobile.png"><img src="mobile.png" width="320" alt="Phone layout with two-column summary cards and vertically stacked charts"></a>
</p>
