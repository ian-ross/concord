# Data products

## Scene lists

For both satellite sensors and cameras?

#### Type

Database rows containing compressed time ranges, using `TimeList` type or
something similar?

#### Keys

- Platform: satellite name (`GOES-19`, `GOES-18`, `NOAA-20`, `NOAA-21`,
  `Suomi-NPP`) or camera type (`GMN` or `MIT` right now).
- Sensor: one of `GOES ABI`, `VIIRS`, or `camera`, plus more as we add them.
- Day: simple date in UTC.
- Region: named extent (`GOES ABI full disk`, `GOES ABI CONUS`, `Concord
  CONUS`, etc.).

For GEO satellites, the region specifies the product, i.e., "`GOES ABI CONUS`"
means `RadC`, `MCMIPC`, etc. products and "`GOES ABI full disk`" means `RadF`,
`MPMIPF`, etc.

For LEO satellites, the region specifies a bounding box geometry for selection
of overlapping data granules.

#### Versioning

We might not need any here: there is no additional metadata outside of the
keys.

#### Prerequisites

None: this information is derived directly from the platform APIs.

#### Notes

- For LEO satellites, when we say we have a scene list for a region, what
  determines whether a particular scene is included in the scene list? Is it
  *any* granule whose bounding box overlaps the region? How does that work
  with the transit finder? Do we just need to add a boundary and filter after
  the fact? (The current VIIRS code doesn't do that yet.)

--------------------------------------------------------------------------------
## Satellite data RGB composites

This includes ash and human-optimized composites for GOES ABI and VIIRS
scenes.

#### Type

Files (COGs).

#### Keys

- Platform: satellite name (GOES or VIIRS platforms).
- Sensor: `GOES ABI` or `VIIRS`.
- Region: as for scene list.
- Datetime: time that exists in scene list for sensor.
- Composite name (`ash`, `human-optimized`).

#### Versioning

- Composite definitions.

#### Prerequisites

- Scene list.


--------------------------------------------------------------------------------
## Satellite contrail detections

Contrail detections for all satellite platforms should be managed under the
same data product.

#### Type

Mask images/NetCDF/Numpy files? Or data frames stored in Parquet, as in MCAST?
These should be files for efficiency, and because we have outlines as polygons
as a separate data product.

#### Keys

- Platform: satellite name (GOES or VIIRS platforms).
- Sensor: `GOES ABI` or `VIIRS`.
- Region: as for scene list.
- Datetime: time that exists in scene list for sensor.

#### Versioning

- Data preparation algorithm.
- Detection model.

#### Prerequisites

- Scene list.


--------------------------------------------------------------------------------
## Satellite contrail outlines

Contrail outlines for all satellite platforms should be managed under the same
data product.

#### Type

Database rows containing polygons using latitude/longitude coordinates.

#### Keys

- Platform: satellite name (GOES or VIIRS platforms).
- Sensor: `GOES ABI` or `VIIRS`.
- Region: as for scene list.
- Datetime: time that exists in scene list for sensor.

#### Versioning

- Data preparation algorithm.
- Detection model.
- Outline algorithm.

#### Prerequisites

- Scene list.
- Contrail detections.


--------------------------------------------------------------------------------
## Camera metadata and calibration

#### Type

- Metadata: database row.
- Calibration: files.

#### Keys

- Platform: camera type (`GMN` or `MIT`, so far).
- Sensor: camera name.
- (Maybe also time, since calibration can change with time.)

#### Versioning

None, I think.

#### Prerequisites

None: these are generated from incoming data, either via the GMN data store,
or manually imported.


--------------------------------------------------------------------------------
## Recordings

 * Recording metadata (keys: camera ID?, time range?) /[combine with scene lists? or something similar?]/


--------------------------------------------------------------------------------
## Advected flight trajectories

#### Type

NetCDF files.

#### Keys

- Time (rounded to 5 minutes).

#### Versioning

- AFCA version.
- Processing algorithm.
- ERA5 data version?

#### Prerequisites

None.


--------------------------------------------------------------------------------
## Advected flight tiles

#### Type

Custom flight files.

#### Keys

- Time (rounded to 5 minutes).

#### Versioning

- `tippecanoe` version.

#### Prerequisites

- Advected flight trajectories.


--------------------------------------------------------------------------------
--------------------------------------------------------------------------------
# Principles

- All data products have a metadata row in the database.
- Some data products have *data* in the database too; others have a file for
  data.
- Every data product has a set of *keys*.
- Every data product has a *version set*, which is a set of algorithm/software
  versions.
- Dependencies between data products are encoded (somehow). Possibly just as a
  DAG in a table that links data product IDs.
- We need to be able to query what products exist. That means we need some
  sort of query interface based on keys and versioning. For example:
  `sensor == VIIRS`, `platform == *`, `2026-06-01 <= day <= 2026-06-07`,
  `version == LATEST`.

--------------------------------------------------------------------------------
--------------------------------------------------------------------------------
# Questions

- How should we handle regions? Store them in the database? Are these bounding
  boxes? Do they have names? **For now, I have a `Region` enumerated type,
  which I'll use in a database column, and the `Region` type has an `extent`
  method to retrieve the extent for any given region.**
- Where does metadata go? Do we have a database row as well as the files for
  file data? **Yes. Every data product has a database row. Some data products
  save their actual data in the database, some save it in a file. A
  database-backed data product may use additional tables.**
- Should platform, sensor and region be replaced with a reference to a scene
  list? **I don't think so: we need the keys for querying and accessing
  data.**
- What about cameras? Should they be treated as sensors just like satellite
  sensors?
- How should versioning data be represented and stored? How do we handle use
  of multiple models for detections so that we can compare results from
  different models?
- Should camera "recordings" be treated as "camera scene lists"?
- When it comes to implementing the workers and workflows to produce these
  data products, how should we organize things?
    - What scale do we build workflows at? (Daily, normally with per-timestep
      tasks, or some other breakdown that makes algorithmic sense.)
    - How do we inject shared/pooled resources into the worker? (Using Hatchet
      lifespans? We might need to implement some sort of pooling for `Store`.)
    - How do we handle intermediate results that need to be shared from one
      workflow step to another? (Add an "intermediate file" API to `Store`,
      allowing for files to be created and purged as needed? Use an external
      cache like Redis?)
    - Where does the code live? Do we implement the task-level steps of each
      workflow within the `base` package so that users of the toolkit can see
      how the primitive data types are composed? That would mean that the
      workflow and task definitions for the worker would be very simple and we
      probably wouldn't need to have a separate `concord-workflows` package.
      Or do we have a separate workflows package and put the processing
      pipelines there?
- What Python package are we going to use for handling satellite data? I think
  `satpy` is probably the right choice: it has good resampling support, does
  compositing nicely, is efficient, will handle all of the instruments we're
  ever likely to use, etc. Let's think about the processing pipeline:
    - **Download the required data.** This should be done separately from any
      `satpy` processing to allow fo data sources that need credentials
      (`satpy` only supports a limited set of download sources). That means
      that the downloader needs to know the platform, sensor and scene time,
      plus the variables/bands that are needed (that means bands for
      composites and for contrail detection). For VIIRS, all bands are in one
      file, but there's a navigation file too. For GOES ABI, the L1b radiances
      are in multiple NetCDF files, one per band, with separate products for
      CONUS and full-disk scenes.
    - **Generate composites.** This can be done directly using `satpy`, though
      we need to take a little care. The ash composites defined in `satpy` for
      GOES ABI and VIIRS are a little different, so we need to add a
      normalizing "enhancement" (`satpy`'s name for scaling, stretching,
      clipping and gamma adjustments). We also need to define a composite and
      a matching enhancement for the human-optimized composite. Writing
      GeoTIFFs with `satpy` is not a problem, but it might be better to use
      `rio-cogeo` for converting to/generating COGs.
    - **Blend and reproject data.** For GOES ABI, we need to blend a CONUS and
      a full-disk scene, and for all satellite instruments we need to
      reproject data from the instrument's native grid to a working LCC grid.
      For GOES ABI, this is the CONUS-centered "Concord grid". For VIIRS,
      we'll reproject to a swath-centered LCC grid with a resolution of 750m,
      based on `satpy`'s report for the optimal bounding box for the swath.
      (Using `satpy` to do EWA reprojection of the incoming VIIRS data handles
      the bow-tie and overlapping scans issue for VIIRS transparently.)
    - **Detect contrails.** Once we have data reprojected to a suitable
      working grid, running the contrail detection model is straightforward,
      though we need to be careful about padding and cropping.
    - **Generate contrail outlines.** Given a contrail detection mask, the
      process to do this relies on having cell corners for the grid that the
      mask is on. The current `Grid` class has a `cell_corners` method for
      doing this.
- I think I would like to have some sort of `Instrument` base class to
  simplify this processing pipeline. Some things are shared between
  instruments, some are unique to one instrument or another.


--------------------------------------------------------------------------------
--------------------------------------------------------------------------------
# Requirements

Each data product needs:

1. A standalone Python representation (the "science" representation). *These
   should be Pydantic models.*
2. A database metadata model (including keys and query semantics). *These
   should be normal SQLAlchemy models.*
3. A storage representation: either a file reference or a database model. *For
   file-based data, paths and file access should be computable from key
   values. For database rows, the data should be stored associated with the
   data product's metadata.*
4. A serialization format for use by the API server. *This should come from
   the base Pydantic model.*
5. A Hatchet workflow to generate a day's worth of data product.

--------------------------------------------------------------------------------
--------------------------------------------------------------------------------
# Matrix

- "Science" means a suitable model derived from `DataProduct` in
  `concord.products` in the `base` package. This also covers the serialization
  needed for the API.
- "Storage" means a suitable database model and migrations for the data
  product metadata in the `storage-local` package. (We'll build query tools as
  we need them.)
- "Serialization" means that the data product classes are suitable for
  faithful Pydantic serialization and deserialization so that they can be used
  in the API server and API-based storage backend.
- "Pipeline" means that there is code for generating the data product from
  input data, all working purely locally, using a `Store` instance for
  retrieving any Concord data products needed as inputs.
- "Workflow" means that there is a Hatchet workflow for the the data product
  suitable for running from the Concord worker: this will use the "pipeline"
  code and a `Store` to save the generated products.


| Data product                     | Science  | Storage  | Serialization | Pipeline | Workflow |
|:---------------------------------|:--------:|:--------:|:-------------:|:--------:|:--------:|
| GOES scene list                  |   DONE   |   DONE   |     DONE      | DONE (1) |   DONE   |
| VIIRS scene list                 | DONE (2) | DONE (2) |   DONE (2)    |          | DONE (2) |
| GOES ABI RGB composites          |   DONE   |          |     DONE      |   DONE   |          |
| GOES ABI contrail detections     |   DONE   |          |     DONE      |   DONE   |          |
| GOES ABI contrail outlines       |   DONE   |          |     DONE      |   DONE   |          |
| VIIRS RGB composites             | DONE (3) |          |     DONE      |          |          |
| VIIRS contrail detections        | DONE (4) |          |     DONE      |          |          |
| VIIRS contrail outlines          | DONE (4) |          |     DONE      |          |          |
| Camera metadata                  |          |          |               |          |          |
| Camera calibrations              |          |          |               |          |          |
| Camera scene list ("recordings") |          |          |               |          |          |
| Camera contrail detections       |          |          |               |          |          |
| Camera contrail outlines         |          |          |               |          |          |
| Advected flight trajectories     | PARTIAL  |          |               |          |          |
| Advected flight tiles            |          |          |               |          |          |
| Camera flight attributions       |          |          |               |          |          |
| Satellite flight attributions    |          |          |               |          |          |
| Contrail timelines               |          |          |               |          |          |

(1) This is the `SceneList.for_day` method. We might want to have some sort of
    central `pipelines` or `processing` package?
(2) This is the same `SceneList` data product as for GOES ABI, but there's a
    different processing pipeline to create it.
(3) Human composite definition for VIIRS is missing.
(4) Done for GOES ABI, should work for VIIRS too.
