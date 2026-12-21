# Creating or Modifying Config Files

These are config options when you deploy, for a single leaf. (The file's name becomes the sub-domain for the stack, so one file for one stack. I.e `Minecraft.java.example.yaml` -> `minecraft.java.example.my-domain.com`). See any `*.example.yaml` in this directory for examples. (If you need to override the domain name to something new when deploying, use the `container_id=` key. See the [CDK Deploy Command](../README.md#container-id) section for more details.)

The code that actually parses these options is in [config_loader.py](../ContainerManager/utils/config_loader.py).

Click here to jump to '[Config File Options](#config-file-options)'. It's the last section, since it's the longest.

## Gotchas when Writing Configs

- [Environment Variables](#containerenvironment) to set **for the container itself** when Writing Configs:
  - **For backups**: Completely Disable. We use EFS behind the scenes. Use the [Volume.EnableBackups](#volumeenablebackups) option if you want backups. **IF you do it inside the container**, you'll be doing backups of backups, and pay a lot more for storage. Plus if your container gets hacked, they'll have access to the backups too.
  - **For updating the server**: Since the container is only up when someone is connected, any "idle update" strategy won't work. The container has to check for updates when it **first** spins up. Also disable so that it doesn't conflict with the [Watchdog.Threshold](#watchdogthreshold) and keep the container up.
  - **For file permissions (UID/GID)**: Set to `1000:1000`. When you access the files through the EC2, this'll make them a LOT easier to modify/upload to.
- **Whitelist users inside of the Configs**: All the containers I've tested so far provide some form of whitelist. You can use it, but it means you have to re-deploy this project every time you add someone. It takes forever, and (might?) kick everyone for a bit. If you can, use the game's built-in whitelist feature instead. (Unless maybe you don't expect it changing often, like with an admin list.)

## Adding a new Example Config to the Repo

1) Ask if it's a container I'll want to support, either by [Issues](https://github.com/Cameronsplaze/AWS-ContainerManager/issues) or [Discussions](https://github.com/Cameronsplaze/AWS-ContainerManager/discussions/categories/q-a). (Even if I don't add it here, I might still help you add it to your fork)
2) Create a new file in this [./Examples](./) directory. Make sure it ends with `*.example.yaml`.
3) Make sure it correctly Synths. (If you're doing a PR, it'll happen automatically)
4) Once it Synths, add it to the "Settings -> Branches -> `main` -> Required Status Checks" list. (If you don't have permissions, remind me to inside the PR please).

## Config File Options

You can also look at the yaml's in the [./Examples](./) directory here to see how each of these are used directly.

The options for the base stack are in [/ContainerManager/README.md](../ContainerManager/README.md#base-stack-config-options).

---

### `Ec2`

- (`dict`, **Required**): Config options for anything Ec2 related.

### `Ec2.InstanceType`

- (`str`, **Required**): The EC2 instance type to use. I.e `r4.large`, `m5.large`, etc. This config option will verify it's a valid EC2 instance type, then replace this block with the [`EC2.Client.describe_instance_types`](https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/ec2/client/describe_instance_types.html#EC2.Client.describe_instance_types) response. (For example, `Ec2.MemoryInfo.SizeInMiB` will become a valid lookup in the stack).

  The ec2 instance must have at least 3 GB of memory, so that the host and guest can both run. **2 GB is reserved for the host**.

   ```yaml
   Ec2:
     InstanceType: m5.large
   ```

### `Ec2.SshCidrAllowed`

- (`list[str]`, Optional, default=`["0.0.0.0/0"]`): A list of CIDR blocks allowed to SSH into the EC2 instance. Set to an empty list to disable completely. Default allows all IP's, but you still need the key-pair from the console to log in. You can lock it to a single IP with `["<YOUR_IP>/32"].`

### `Ec2.GameCidrAllowed`

- (`list[str]`, Optional, default=`["0.0.0.0/0"]`): A list of CIDR blocks allowed to connect to the container ports. Same rules as [Ec2.SshCidrAllowed](#ec2sshcidrallowed) apply.

---

### `Container`

- (`dict`, **Required**): Config options for anything Container related.

### `Container.Image`

- (`str`, **Required**): The Docker image to use. I.e `itzg/minecraft-server`, `lloesche/valheim-server`, etc.

   ```yaml
   Container:
     Image: itzg/minecraft-server
   ```

### `Container.Ports`

- (`list`, **Required**): The list of ports to expose, in the form of `Protocol: PortNumber`. I.e:

   ```yaml
   Container:
     Ports:
       - TCP: 25565
       - UDP: 1234
       # ...
   ```

### `Container.Environment`

- (`dict`, Optional): The environment variables to pass into the container, as key-value pairs.

   ```yaml
   Container:
     Environment:
       EULA: True
       TYPE: "PAPER"
      # ...
   ```

---

### `Volume`

- (`dict`, Optional): Config options for the Volume (Persistent Storage).

   For Example:

   ```yaml
  Volume:
    EnableBackups: True
    KeepBackupDays: 365
    Paths:
      # Holds server config info
      - Path: /config
      # Holds server download file (Faster startup if it doesn't have to re-download every time).
      - Path: /opt/valheim
   ```

Everything goes inside a single S3 bucket behind the scenes. It has `Intelligent Tiering` enabled, so files will move to cheaper storage if they're not accessed for a month.

### `Volume.EnableBackups`

- (`bool`, Optional, default=`if "maturity" == "prod"`): If you should enable backups for the volume. This will increase the cost of the volume, BUT you'll have backups. (Maturity defaults to `prod` if not set. See [more info here](../README.md#maturity)). Backups are taken whenever the container spins down.

### `Volume.KeepBackupDays`

- (`int`, Optional, default=`90`): How many days to keep backups for. (If you don't [enable backups](#volumeenablebackups), this option is ignored). This is forced to `7` days if on `maturity.DEVEL` to save costs.

### `Volume.KeepOnDelete`

- (`bool`, Optional, default=`if "maturity" == "prod"`): If you should keep the data when the stack is destroyed. (Maturity defaults to `prod` if not set. See [more info here](../README.md#maturity)).

### `Volume.DefaultEfsCacheFileMb`

- (`int`, Optional, default=`256`): `AWS S3 Files` will pull files into EFS that's less than this size. This gives us a fast "cache", useful for heavy read-writes (which all game-servers are).

  Media Servers need to set this to `0` on their media directory. Otherwise a read on a single video, would try to pull the entire library into EFS. Even videos larger than this, would still get "read", and pulled out of Intelligent Tiering. `S3 Files` is disabled at `0` for that path.

  Anything that does random I/O should be under this size (like databases). If it's a sequential I/O, it can be larger than this and be fine.

   ```yaml
   Volume:
     DefaultEfsCacheFileMb: 256
     Paths:
       - Path: /opt/valheim
   ```

### `Volume.Paths`

- (`list[dict]`, **Required**): Info on each path to persist, and configuration options for that path.

   ```yaml
   Volume:
     EnableBackups: False
     KeepOnDelete: False
     Paths:
       - Path: /opt/valheim
         EfsCacheFileMb: 256

       - Path: /data
         ReadOnly: False
   ```

### `Volume.Paths[*].Path`

- (`str`, **Required**): The path inside the container to persist. I.e `/data`, `/opt/valheim`, `/config`, etc.

### `Volume.Paths[*].ReadOnly`

- (`bool`, Optional, default=`False`): If the path should be read-only.

   ```yaml
   Volume:
     Paths:
       - Path: /config
         ReadOnly: True
   ```

### `Volume.Paths[*].EfsCacheFileMb`

- (`int`, Optional, default=`None`): Overrides the [Volume.DefaultEfsCacheFileMb](#volumedefaultefscachefilemb) for **this path only**. (Useful for media servers, where you want to disable the EFS Cache.).

   ```yaml
   Volume:
     Paths:
       - Path: /var/config

       - Path: /media
         EfsCacheFileMb: 0
   ```

---

### `Watchdog`

- (`dict`, **Required**): Config options for how long to wait before shutting down, and what is considered to be "idle".

### `Watchdog.Threshold`

- (`int`, **Required**): Kilobytes per Minute. If there's less than this for `MinutesWithoutConnections` long, the container will spin down.

   **To find this number**: just set it to `1` to deploy the stack. Then go into the `ContainerManager-<container-id>-Dashboard` and check the `Alarm: Container Activity` Graph. Since you set a low value, it won't ever spin down. **DON'T** connect, just watch the graph for ~15 minutes and see what it peaks at. Set this value to just above that.

   If you're having problems with the container spinning down too quickly, you'll have to lower this number. If it's staying up too long, you'll have to raise it.

   I couldn't make this have a default, because it's way too different for each game. If I default it to 20, there's a risk of people not reading docs, and having an instance left up 24/7.

### `Watchdog.MinutesWithoutConnections`

- (`int`, Optional, default=`7`): How many minutes below the [threshold](#watchdogthreshold) before shutting down.

   ```yaml
   Watchdog:
     # If you don't get more than 220 KiB per minute into the container for 10 minutes, shut down:
     Threshold: 220
     MinutesWithoutConnections: 10
   ```

### `Watchdog.DatapointsToAlarm`

- (`int`, Optional, default=`None`): How many of the [MinutesWithoutConnections](#watchdogminuteswithoutconnections) minutes have to be below the [threshold](#watchdogthreshold) before shutting down. By default it's all of them, so a single minute of traffic resets the count. Lower it if the container gets random short spikes of traffic while nobody is connected. Must be between `1` and `MinutesWithoutConnections`. (AWS docs: [datapointsToAlarm](https://docs.aws.amazon.com/cdk/api/v2/docs/aws-cdk-lib.aws_cloudwatch.Alarm.html#datapointstoalarm))

   ```yaml
   Watchdog:
     Threshold: 220
     # Shut down if 8 out of the last 10 minutes were below the threshold:
     MinutesWithoutConnections: 10
     DatapointsToAlarm: 8
   ```

### `Watchdog.InstanceLeftUp`

- (`dict`, Optional): Config options for what to do if the instance is left up for a long time.

   ```yaml
   Watchdog:
     InstanceLeftUp:
       # If the instance has been up for 12 hours, alert the admin:
       DurationHours: 12 # Default=8
       # And shut it down:
       ShouldStop: True # Default=False
   ```

### `Watchdog.InstanceLeftUp.DurationHours`

- (`int`, Optional, default=`8`): How many hours before alarming the instance has been running this long. ALL alerts happen through [AlertSubscription](#alertsubscription).

### `Watchdog.InstanceLeftUp.ShouldStop`

- (`bool`, Optional, default=`False`): When [DurationHours](#watchdoginstanceleftupdurationhours) is reached: Should the container stop?

---

### `AlertSubscription`

- (`dict`, Optional): Any number of key-value pairs, where the key is the [protocol](https://docs.aws.amazon.com/cdk/api/v2/docs/aws-cdk-lib.aws_sns.SubscriptionProtocol.html) (i.e "Email"), and the value is a whitespace separated list (i.e `Does@Not.Exist Does@Not.Exist2`)

   ```yaml
   AlertSubscription:
     Email: |
       DoesNotExist1@gmail.com
       DoesNotExist2@gmail.com
   ```

   Options like `SMS` and `HTTPS` I hope to add [at some point](https://github.com/Cameronsplaze/AWS-ContainerManager/issues/22), but `Email` was the easiest to just get off the ground.

   Adding subscriptions here instead of [the base stack config](../ContainerManager/README.md#alertsubscription), will only give you *some* of the events, and only specific to *this* stack. Mainly used for friends connecting to the game they love. Only have someone subscribed to this, **OR** the base stack, **NOT BOTH**. (Otherwise you'll just get notified twice, there's no point).

   (It's setup like this, so a single GitHub Secret can pass in any number of emails)

---

### `Dashboard`

- (`dict`, Optional): Config options for the CloudWatch Dashboard.

   ```yaml
   Dashboard:
     # Look back an hour by default:
     IntervalMinutes: 60
     # If logs already have a timestamp in them:
     ShowContainerLogTimestamp: False
   ```

### `Dashboard.Enabled`

- (`bool`, Optional, default=`True`): If the dashboard should be enabled. You only get 3 free dashboards (per month?), so if you have a lot of stacks, you might want to disable this.

### `Dashboard.IntervalMinutes`

- (`int`, Optional, default=`30`): When you're viewing the dashboard, the default time to look back for all the graphs.

### `Dashboard.ShowContainerLogTimestamp`

- (`bool`, Optional, default=`True`): For the Container Log Widget, if you should show the timestamp field or not. (If the container log message already has them, you can disable this one then).

---
